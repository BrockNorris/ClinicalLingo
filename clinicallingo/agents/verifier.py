"""Verifier: (ResearchHandoff, DraftHandoff) -> VerifierVerdict.

Role: decide whether the draft may be shown. Allowed tools: none. Denied: retrieval and the web;
it must judge the draft against the same evidence the Explainer was given, not go and find its own.

Two layers, cheapest first:
  1. Deterministic checks (no model):
       term_match    word mode: the term has its own entry (exact/synonym) or its own web passages.
                     A merely similar entry is not enough: "hyperechoic" must never be answered from
                     the "hypoechoic" entry.                                    fail -> reject
       numbers_kept  sentence/page: every number in the original is in the rewrite.   fail -> revise
       negation_kept sentence/page: a negative finding stays negative.                fail -> revise
       cites_evidence the draft cites or mentions a retrieved entry.            fail -> LOW confidence
  2. Faithfulness judge (one model call): does the draft contradict the evidence / the original?
       It can only LOWER confidence: an objection, or no usable answer, caps the result at MEDIUM and
       the objection is shown to the student. It never triggers a rewrite and never rejects.

The judge is the same small model that wrote the draft, so it is the weaker layer; the
deterministic checks are the ones to rely on. An earlier version let a judge objection trigger a
revision; the 2026-11-29 eval run showed the judge objecting to a correct rewrite ("appears darker")
and the forced revision turning it into a wrong one ("appears lighter"), so that was removed. What this agent cannot catch: a draft that is
faithful to evidence which is itself wrong.
"""
from __future__ import annotations

import logging
import re

from ..contracts import Check, DraftHandoff, ResearchHandoff, RetrievalResult, VerifierVerdict
from ..inference.backend import ModelBackend, ModelError
from ..postprocess import ParseFailure, parse_json_lenient
from ..prompts import build_judge_prompt, build_text_judge_prompt
from ..runlog import StageTimer
from .researcher import is_entry_for

log = logging.getLogger("clinicallingo.agents.verifier")

# "1" is left out on purpose: "one" appears in ordinary prose ("no one", "one of") and would hide a dropped 1.
_SPELLED = {"2": "two", "3": "three", "4": "four", "5": "five",
            "6": "six", "7": "seven", "8": "eight", "9": "nine", "10": "ten",
            "11": "eleven", "12": "twelve", "13": "thirteen", "14": "fourteen", "15": "fifteen",
            "16": "sixteen", "17": "seventeen", "18": "eighteen", "19": "nineteen", "20": "twenty"}
# "second" is left out for the same reason as "one": it is an ordinary word ("a second look", a unit of time).
_ORDINAL = {"3": "third", "4": "fourth", "5": "fifth", "6": "sixth", "7": "seventh", "8": "eighth", "9": "ninth",
            "10": "tenth", "11": "eleventh", "12": "twelfth"}
# A reference number: 3, 3-2, 12.4, 3\u20131 (any dash a textbook or a phone's text capture produces), with a panel letter.
_REF_NUM = r"\d+(?:\s?[-.:\u2010-\u2015\u2212]\s?\d+)*[A-Za-z]?"
_REFERENCE = re.compile(
    # "Figures 4 and 5", "Figs. 3-1, 3-2", "pp. 112-114", "Tables 2 to 4": a plural label takes the whole list
    r"\b(?:fig(?:ure)?s\.?|tables|eqs\.?|equations|pp\.?|pages|chapters|sections)\s*" + _REF_NUM
    + r"(?:(?:\s*(?:,|and|&|to|through))+\s*" + _REF_NUM + r")*"
    # "Figure 3-2", "Fig. 12.4A", "Table 6", "p. 112", "Chapter 7", "Eq. 2"
    + r"|\b(?:fig(?:ure)?\.?|table|eq\.?|equation|p\.|page|chapter|ch\.|section)\s*" + _REF_NUM
    # numbered citations: [12], [3, 4]
    + r"|\[\d+(?:\s*[,\u2013-]\s*\d+)*\]", re.IGNORECASE)
_NEGATION = re.compile(r"\b(no|not|without|absent|negative|none|never|neither|nor)\b|n't\b", re.IGNORECASE)
MAX_ISSUES = 3


def missing_numbers(original: str, rewritten: str) -> list[str]:
    """Numbers in the original that are absent from the rewrite (as digits, spelled out for 2-20, or as an
    ordinal for 3-12). Figure/table/page references are not clinical facts and are ignored. Known limits:
    spelled-out numbers above twenty and "2" written as "second" are reported as missing (a false alarm,
    which costs one revision); it does not check that a number is still attached to the same structure."""
    original = _REFERENCE.sub(" ", original).replace(",", "")
    out, missing = rewritten.lower().replace(",", ""), []
    for n in dict.fromkeys(re.findall(r"\d+(?:\.\d+)?", original)):
        if re.search(r"(?<![\d.])%s(?!\d|\.\d)" % re.escape(n), out):
            continue
        if n in _SPELLED and re.search(r"\b%s\b" % _SPELLED[n], out):
            continue
        if n in _ORDINAL and re.search(r"\b%s\b" % _ORDINAL[n], out):  # "C3-C6" -> "third through sixth"
            continue
        missing.append(n)
    return missing


def negation_kept(original: str, rewritten: str) -> bool:
    """Coarse: a negative original needs some negative wording in the rewrite. It cannot tell WHICH
    finding is negated, so "no stones" -> "stones are present, which is not normal" passes; the judge
    is the only cover for that."""
    return not _NEGATION.search(original) or bool(_NEGATION.search(rewritten))


def term_supported(term: str, retrieval: RetrievalResult) -> tuple[bool, str]:
    t = term.strip().lower()
    for c in retrieval.chunks:
        if c.index_name == "web_cache":
            if c.term.strip().lower() == t:
                return True, f"web passage fetched for this term ({c.source})"
        elif is_entry_for(c, term):  # the entry's headword or a listed synonym, not merely a word inside the phrase
            return True, f'dictionary entry "{c.term}"'
    return False, "closest entries: " + (", ".join(c.term for c in retrieval.chunks[:3]) or "none")


class Verifier:
    name = "verifier"

    def __init__(self, backend: ModelBackend):
        self.backend = backend

    def _judge(self, prompt) -> tuple[bool | None, list[str]]:
        """(faithful, problems). faithful is None when the judge gave no usable answer."""
        try:
            obj = parse_json_lenient(self.backend.generate(prompt))
        except (ModelError, ParseFailure) as e:
            log.warning("faithfulness judge unavailable: %s", e)
            return None, []
        if not isinstance(obj.get("faithful"), bool):
            return None, []
        problems = [str(p).strip() for p in (obj.get("problems") or []) if str(p).strip()][:MAX_ISSUES]
        if obj["faithful"]:
            return True, []
        # a "no" is a "no" even when the judge names nothing: it must never raise the outcome
        return False, problems or ["The checker judged the draft inconsistent with its source but did not say where; "
                                   "re-check every fact against the entries and the original."]

    def judge_text(self, text: str, retrieval: RetrievalResult) -> tuple[bool | None, list[str]]:
        """For model-written text outside the main draft (quiz reference answers, the quiz re-explanation)."""
        if not retrieval.chunks or not text.strip():
            return None, []
        return self._judge(build_text_judge_prompt(text, retrieval))

    def check(self, research: ResearchHandoff, draft: DraftHandoff, timer: StageTimer, stage: str = "verify"
              ) -> VerifierVerdict:
        req, retrieval, res = research.request, research.retrieval, draft.result
        if res.status != "ok":
            return VerifierVerdict(verdict="pass", confidence="LOW",
                                   checks=[Check(name="has_draft", passed=False, detail=f"status {res.status}")])
        checks: list[Check] = []
        issues: list[str] = []
        with timer.stage(stage):
            if req.mode == "word":
                ok, detail = term_supported(req.text, retrieval)
                checks.append(Check(name="term_match", passed=ok, detail=detail))
                if not ok:
                    return VerifierVerdict(verdict="reject", checks=checks, confidence="LOW",
                                           issues=[f'There is no dictionary entry for "{req.text}" ({detail}).'])
            else:
                rewritten = res.rewrite.rewritten if res.rewrite else ""
                missing = missing_numbers(req.text, rewritten)
                checks.append(Check(name="numbers_kept", passed=not missing,
                                    detail="missing: " + ", ".join(missing) if missing else "all numbers kept"))
                if missing:
                    issues.append("The rewrite dropped or changed these numbers from the original: "
                                  + ", ".join(missing) + ". Keep every number and its unit exactly as written.")
                neg = negation_kept(req.text, rewritten)
                checks.append(Check(name="negation_kept", passed=neg,
                                    detail="negative wording kept" if neg else "the original is negative; the rewrite is not"))
                if not neg:
                    issues.append("The original states a negative finding (no / not / without); the rewrite must keep it negative.")
            checks.append(Check(name="cites_evidence", passed=res.grounded,
                                detail="cites or mentions a retrieved entry" if res.grounded else "mentions no retrieved entry"))
            if issues:
                return VerifierVerdict(verdict="revise", checks=checks, issues=issues, confidence="LOW")

            faithful, problems = self._judge(build_judge_prompt(req, res, retrieval))
            if faithful is None:
                checks.append(Check(name="faithfulness_judge", passed=False, detail="judge gave no usable answer"))
                return VerifierVerdict(verdict="pass", checks=checks, confidence="MEDIUM" if res.grounded else "LOW",
                                       issues=["The automatic meaning check could not be completed."])
            checks.append(Check(name="faithfulness_judge", passed=faithful,
                                detail="no contradiction found" if faithful else "; ".join(problems)))
            if not faithful:
                return VerifierVerdict(
                    verdict="pass", checks=checks, confidence="MEDIUM" if res.grounded else "LOW",
                    issues=["The automatic meaning check raised a concern (it is sometimes wrong; compare with your "
                            "textbook): " + p for p in problems])
        if not res.grounded:
            return VerifierVerdict(verdict="pass", checks=checks, confidence="LOW",
                                   issues=["The answer does not cite or mention any retrieved entry."])
        return VerifierVerdict(verdict="pass", checks=checks, confidence="HIGH")
