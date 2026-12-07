"""Explainer: ResearchHandoff -> DraftHandoff.

Role: write the definition card or plain-language rewrite from the handed evidence only.
Allowed tools: none. Denied: retrieval and the web, so it cannot widen its own evidence.
Its context is exactly one prompt: the request plus the numbered entries (plus the Verifier's
notes on a revision). Nothing is carried between requests, so there is nothing to compress;
the entry count is already capped by the retrieval contract (5 / 8 / 12 by mode).

It reports LOW unless the draft parsed, validated, and cites or mentions a retrieved entry.
The handoff carries the typed result only; the raw model text and the prompt stay here.
"""
from __future__ import annotations

import logging
import re

from ..config import MAX_KEY_TERMS, USE_JSON_SCHEMA
from ..unknown_terms import advanced_terms_without_entry
from ..contracts import DraftHandoff, ExplainResult, KeyTerm, Prompt, ResearchHandoff, RetrievalResult
from ..inference.backend import ModelBackend, ModelError, ModelTimeout
from ..postprocess import to_result
from ..prompts import build_prompt
from ..runlog import StageTimer

log = logging.getLogger("clinicallingo.agents.explainer")


def _first_sentence(text: str, cap: int = 220) -> str:
    s = re.split(r"(?<=[.!?])\s+", text.strip(), maxsplit=1)[0]
    return s if len(s) <= cap else s[:cap].rsplit(" ", 1)[0] + "..."


def ground_key_terms(result: ExplainResult, retrieval: RetrievalResult) -> tuple[ExplainResult, list[str]]:
    """Key-term meanings come from the dictionary, not from the model.

    The model only chooses WHICH terms to list. Each chosen term that has its own entry (headword or
    synonym) gets that entry's first sentence as its meaning; a term with no entry is dropped, and the list
    is capped at MAX_KEY_TERMS. Returns (result, dropped terms).

    Why: the eval run showed a correct rewrite sitting above a model-written gloss that said the opposite
    ("hypoechoic: appears lighter"), which no check covered; and long model-written lists ran past the token
    limit and cut the JSON off. A gloss copied from the entry cannot contradict the entry."""
    if result.status != "ok" or result.rewrite is None:
        return result, []
    by_name: dict[str, str] = {}
    for c in retrieval.chunks:
        if c.index_name != "web_cache":
            for name in [c.term, *c.synonyms]:
                by_name.setdefault(name.strip().lower(), _first_sentence(c.text))
    kept, dropped, seen = [], [], set()
    for kt in result.rewrite.key_terms:
        key = kt.term.strip().lower()
        if key in by_name and key not in seen and len(kept) < MAX_KEY_TERMS:
            seen.add(key)
            kept.append(KeyTerm(term=kt.term.strip(), plain_meaning=by_name[key]))
        elif key not in seen:
            dropped.append(kt.term)
    rewrite = result.rewrite.model_copy(update={"key_terms": kept})
    return result.model_copy(update={"rewrite": rewrite}), dropped


class Explainer:
    name = "explainer"

    def __init__(self, backend: ModelBackend, use_schema: bool = USE_JSON_SCHEMA):
        self.backend = backend
        self.use_schema = use_schema

    def run(self, research: ResearchHandoff, timer: StageTimer, revision_notes: list[str] | None = None,
            stage: str = "draft") -> DraftHandoff:
        req, retrieval = research.request, research.retrieval
        prompt = build_prompt(req, retrieval, revision_notes=revision_notes, use_schema=self.use_schema)
        stricter = Prompt(**{**prompt.model_dump(), "user": prompt.user + "\n\nYour previous reply was not a valid "
                             "JSON object. Reply with ONLY the JSON object, no prose, no markdown."})
        retries, stats, reasons = 0, {}, []
        try:
            try:
                with timer.stage(stage):
                    raw = self.backend.generate(prompt)
                stats = dict(getattr(self.backend, "last_stats", {}) or {})
                result = to_result(req, retrieval, raw)
            except ModelTimeout:
                raise
            except ModelError as e:  # e.g. Ollama 500 "token repeat limit reached": worth one more try
                log.warning("model error (%s); retrying once", e)
                reasons.append(f"first attempt failed: {str(e)[:120]}")
                result = ExplainResult(mode=req.mode, status="parse_failed", message=str(e))
            if result.status == "parse_failed":
                retries = 1
                with timer.stage(f"{stage}_retry"):
                    raw = self.backend.generate(stricter)
                stats = dict(getattr(self.backend, "last_stats", {}) or {})
                result = to_result(req, retrieval, raw)
        except ModelTimeout as e:
            result = ExplainResult(mode=req.mode, status="model_timeout", message=str(e))
        except ModelError as e:
            result = ExplainResult(mode=req.mode, status="model_error", message=str(e))

        result, dropped = ground_key_terms(result, retrieval)
        if dropped:
            log.info("key terms without a dictionary entry were dropped: %s", dropped)
        if result.status == "ok" and result.rewrite is not None:
            # name the hard terms the dictionary cannot explain, so the gap is visible instead of silent
            result = result.model_copy(update={"not_in_dictionary": advanced_terms_without_entry(req.text)})
        if result.status == "ok" and result.grounded:
            confidence = "HIGH"
        else:
            confidence = "LOW"
            reasons.append("the draft does not cite or mention any retrieved entry" if result.status == "ok"
                           else f"no usable draft ({result.status})")
        return DraftHandoff(result=result, retries=retries, model_stats=stats, confidence=confidence, reasons=reasons)
