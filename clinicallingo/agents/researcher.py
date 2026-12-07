"""Researcher: ValidatedRequest -> ResearchHandoff.

Role: find the evidence the answer must rest on, and say how good it is.
Allowed tools: dictionary retrieval (local), web search (network, allow-listed).
Denied: writing anything the student reads. It returns entries and a confidence, nothing else.

Decisions it makes (word mode):
  1. Exact dictionary hit            -> done, HIGH. No model call.
  2. No exact hit, close spellings   -> one model call chooses a candidate or NONE. A choice outside the
                                        candidate list is ignored. A correction caps confidence at MEDIUM
                                        and is always shown to the student.
  3. Still weak                      -> web tool, if allowed and its circuit breaker is not open.
Sentence/page mode never calls the web tool unless forced; evidence is whatever terms the text contains.

Context: one request, no memory between requests. Nothing to compress.
"""
from __future__ import annotations

import difflib
import logging
import re
from time import perf_counter

from ..config import SPELLING_CANDIDATES, SPELLING_CUTOFF
from ..contracts import ResearchHandoff, RetrievalResult, ToolCall, ValidatedRequest
from ..inference.backend import ModelBackend, ModelError
from ..postprocess import ParseFailure, parse_json_lenient
from ..prompts import build_correction_prompt
from ..reliability import CircuitBreaker, breaker
from ..retrieval.retriever import Retriever
from ..runlog import StageTimer
from ..sanitize import sanitize_passage

log = logging.getLogger("clinicallingo.agents.researcher")


def is_entry_for(chunk, term: str) -> bool:
    """The dictionary entry IS this term (its headword or a listed synonym). A lexical hit alone is not
    enough: "mass effect" contains the entry "mass" but is not that entry."""
    t = term.strip().lower()
    return chunk.index_name != "web_cache" and t in [chunk.term.lower(), *(s.lower() for s in chunk.synonyms)]


def mentions_term(text: str, term: str) -> bool:
    """Every word of the term appears in the text as a whole word (a plural counts). "bifid" is not in
    "Bifidobacterium bifidum"; "odontoid" is in "odontoid fracture"."""
    words = re.findall(r"[A-Za-z0-9]+", term)
    return bool(words) and all(re.search(r"\b%s(?:s|es)?\b" % re.escape(w), text, re.IGNORECASE) for w in words)


def _exact(r: RetrievalResult, req: ValidatedRequest) -> bool:
    if req.mode == "word":
        return any(is_entry_for(c, req.text) for c in r.chunks)
    return any(c.score >= 0.999 and c.index_name != "web_cache" for c in r.chunks)  # a term in the text has an entry


def _has_web(r: RetrievalResult, term: str) -> bool:
    return any(c.index_name == "web_cache" and c.term.strip().lower() == term.strip().lower() for c in r.chunks)


class Researcher:
    name = "researcher"

    def __init__(self, retriever: Retriever, backend: ModelBackend, web_breaker: CircuitBreaker | None = None):
        self.retriever = retriever
        self.backend = backend
        self.web_breaker = web_breaker or breaker("web_tool")

    def _spelling_candidates(self, typed: str) -> list[str]:
        names: dict[str, str] = {}
        for e in self.retriever.medical.entries:
            for n in [e["term"]] + list(e.get("synonyms", []) or []):
                names.setdefault(n.lower(), e["term"])
        close = difflib.get_close_matches(typed.lower(), list(names), n=SPELLING_CANDIDATES, cutoff=SPELLING_CUTOFF)
        return list(dict.fromkeys(names[c] for c in close))

    def _choose(self, typed: str, candidates: list[str]) -> str | None:
        try:
            choice = str(parse_json_lenient(self.backend.generate(build_correction_prompt(typed, candidates))).get("choice", ""))
        except (ModelError, ParseFailure) as e:
            log.warning("spelling decision unavailable: %s", e)
            return None
        return next((c for c in candidates if c.lower() == choice.strip().lower()), None)

    def run(self, req: ValidatedRequest, timer: StageTimer, allow_web: bool = True, force_web: bool = False
            ) -> ResearchHandoff:
        reasons: list[str] = []
        calls: list[ToolCall] = []
        corrected_from: str | None = None

        with timer.stage("research"):
            r = self.retriever.retrieve(req, allow_web=False)

        if req.mode == "word" and not _exact(r, req):
            candidates = self._spelling_candidates(req.text)
            if candidates:
                with timer.stage("research_spelling"):
                    choice = self._choose(req.text, candidates)
                if choice:
                    corrected_from, req = req.text, ValidatedRequest(text=choice, mode="word", char_count=len(choice))
                    reasons.append(f'no entry for "{corrected_from}"; treated as a misspelling of "{choice}"')
                    r = self.retriever.retrieve(req, allow_web=False)

        # Web lookup: forced, or a single term with no entry of its own and no passages already cached for it.
        need_web = force_web or (req.mode == "word" and not _exact(r, req) and not _has_web(r, req.text))
        if need_web:
            if not allow_web:
                reasons.append("the dictionary match is weak and web lookup is switched off")
            elif self.retriever.web_tool is None:
                reasons.append("the dictionary match is weak and no web tool is configured")
            elif not self.web_breaker.allow():
                calls.append(ToolCall(tool="web_search", query=req.text, ok=False,
                                      note="skipped: circuit breaker open after repeated failures"))
                reasons.append("web lookup skipped because it has been failing")
            else:
                t0 = perf_counter()
                with timer.stage("web_search"):
                    r = self.retriever.retrieve(req, allow_web=True, force_web=True)
                failed = r.web_failed
                (self.web_breaker.record_failure if failed else self.web_breaker.record_success)()
                calls.append(ToolCall(tool="web_search", query=req.text, ok=not failed, note=r.web_error,
                                      ms=round((perf_counter() - t0) * 1000, 1)))
                if failed:
                    reasons.append(f"web lookup failed: {r.web_error}")

        # Web passages were written by someone else; clean them again on the way into a prompt.
        chunks, off_topic = [], 0
        for c in r.chunks:
            if c.index_name == "web_cache":
                text, _ = sanitize_passage(c.text)
                if not text:
                    continue
                # A search for "bifid" returned a page about Bifidobacterium, and the answer said bifid "relates to
                # bacteria" (phone test, 2026-12-06). A passage fetched for a term must actually use that term.
                if req.mode == "word" and c.term.strip().lower() == req.text.strip().lower() and not mentions_term(text, req.text):
                    off_topic += 1
                    continue
                c = c.model_copy(update={"text": text})
            chunks.append(c)
        if off_topic:
            reasons.append(f"{off_topic} web passage(s) that never use the term were discarded")
        r = r.model_copy(update={"chunks": chunks})

        if _exact(r, req):
            confidence = "MEDIUM" if corrected_from else "HIGH"
        elif not r.chunks:
            confidence = "LOW"
            reasons.append("nothing relevant was found")
        elif req.mode == "word" and _has_web(r, req.text):
            confidence = "MEDIUM"
            reasons.append("no dictionary entry; the answer rests on web passages")
        elif req.mode == "word":
            confidence = "LOW"
            reasons.append("no entry for this exact term; only entries with a related meaning were found")
        else:
            confidence = "MEDIUM"
            reasons.append("no term in the text has its own dictionary entry; only related entries were found")
        log.info("researcher: confidence=%s chunks=%d corrected_from=%r tool_calls=%d",
                 confidence, len(r.chunks), corrected_from, len(calls))
        return ResearchHandoff(request=req, retrieval=r, corrected_from=corrected_from, tool_calls=calls,
                               confidence=confidence, reasons=reasons)
