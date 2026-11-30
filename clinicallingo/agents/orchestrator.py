"""Orchestrator: plain code, not a model.

    validate -> Researcher -> Explainer -> Verifier -> [one revision -> Verifier] -> output

Rules it enforces:
  - Final confidence is the LOWEST reported by any agent. A handoff with no confidence counts as LOW.
  - At most one revision. If the second draft still fails, it is shown as LOW with the issues listed;
    the loop never runs a third time.
  - A Verifier "reject" replaces the draft with a not-found result; the rejected text is not shown.
  - Every model call (via GuardedBackend) and any embedding failure feed one Ollama circuit breaker;
    while it is open, new requests fail fast instead of waiting on a server that is down.
Returns the same (ExplainResult, RetrievalResult, RunLog) tuple as the single-pass pipeline.
"""
from __future__ import annotations

import logging
from pathlib import Path

from ..config import INPUT_LIMITS
from ..contracts import (DefinitionCard, DraftHandoff, ExplainResult, RawInput, ResearchHandoff, RetrievalResult,
                         RunLog, VerifierVerdict)
from ..inference.backend import ModelBackend, ModelError
from ..output import render
from ..reliability import CircuitBreaker, breaker
from ..retrieval.embedder import EmbedderError
from ..runlog import StageTimer, new_run_id, now_iso, write_run
from ..validation import InputValidationError, validate
from .explainer import Explainer
from .researcher import Researcher
from .verifier import Verifier

log = logging.getLogger("clinicallingo.agents.orchestrator")
_RANK = {"LOW": 0, "MEDIUM": 1, "HIGH": 2}


def lowest(*levels: str | None) -> str:
    return min((lv if lv in _RANK else "LOW" for lv in levels), key=_RANK.__getitem__)


def retrieval_info(r: RetrievalResult) -> dict:
    return {
        "k": len(r.chunks), "coverage": round(r.coverage, 3),
        "top_score": round(r.chunks[0].score, 3) if r.chunks else None,
        "used_web": r.used_web, "web_cache_hit": r.web_cache_hit, "lexical_hits": r.lexical_hits,
        "indexes": sorted({c.index_name for c in r.chunks}), "sources": [c.source for c in r.chunks],
        "web_error": r.web_error,
    }


class GuardedBackend(ModelBackend):
    """Reports the outcome of every model call (draft, judge, spelling, quiz) to the Ollama circuit breaker."""

    def __init__(self, inner: ModelBackend, cb: CircuitBreaker):
        self.inner, self.cb, self.name = inner, cb, inner.name

    def info(self) -> dict:
        return self.inner.info()

    @property
    def last_stats(self) -> dict:
        return getattr(self.inner, "last_stats", {}) or {}

    def generate(self, prompt):
        try:
            out = self.inner.generate(prompt)
        except ModelError:
            self.cb.record_failure()
            raise
        self.cb.record_success()
        return out


class Orchestrator:
    def __init__(self, researcher: Researcher, explainer: Explainer, verifier: Verifier, backend: ModelBackend,
                 run_log_path: Path, inject: str | None = None, ollama_breaker: CircuitBreaker | None = None):
        self.researcher, self.explainer, self.verifier = researcher, explainer, verifier
        self.backend, self.run_log_path, self.inject = backend, run_log_path, inject
        self.ollama_breaker = ollama_breaker or breaker("ollama")

    def run(self, text: str, mode: str, allow_web: bool = True, force_web: bool = False, on_stage=None
            ) -> tuple[ExplainResult | None, RetrievalResult | None, RunLog]:
        run_id, timer = new_run_id(), StageTimer(on_stage)
        agents: list[dict] = []

        def finish(result: ExplainResult | None, retrieval: RetrievalResult | None, status: str,
                   input_chars: int, error: str | None = None, model: dict | None = None):
            rendered = None
            if result is not None:
                with timer.stage("output"):
                    rendered = render(result, retrieval)
            entry = RunLog(
                run_id=run_id, ts=now_iso(), command="explain", mode=mode, input_chars=input_chars,
                stages=timer.stages, latency_ms=timer.finish(),
                retrieval=retrieval_info(retrieval) if retrieval is not None else {}, model=model or {},
                status=status, grounded=result.grounded if result else None,
                low_confidence=result.low_confidence if result else None,
                output={"rendered": rendered, "result": result.model_dump(exclude_none=True)} if result else {},
                error=error, injected_failure=self.inject,
                confidence=result.confidence if result else None, agents=agents)
            write_run(entry, self.run_log_path)
            return result, retrieval, entry

        if self.inject == "oversized_input":
            text = text + " x" * (INPUT_LIMITS.get(mode, 64) // 2 + 2)
        try:
            with timer.stage("validate"):
                req = validate(RawInput(text=text, mode=mode))
        except InputValidationError as e:
            log.warning("validation rejected input: %s", e.reason)
            return finish(None, None, "rejected_input", len(text or ""), error=f"rejected_input: {e.reason}")
        mode = req.mode

        def fail(status: str, message: str, retrieval: RetrievalResult | None = None):
            res = ExplainResult(mode=req.mode, status=status, message=message, confidence="LOW")
            return finish(res, retrieval or RetrievalResult(), status, req.char_count, error=message,
                          model={"backend": self.backend.name})

        if not self.ollama_breaker.allow():
            return fail("model_error", "Ollama has failed repeatedly; not calling it again for up to "
                        f"{self.ollama_breaker.reset_s:.0f} s (circuit breaker open).")

        # --- Researcher -------------------------------------------------------------------
        try:
            research = self.researcher.run(req, timer, allow_web=allow_web, force_web=force_web)
        except EmbedderError as e:
            self.ollama_breaker.record_failure()
            agents.append({"agent": "researcher", "error": str(e)[:300]})
            return fail("retrieval_error", str(e))
        if self.inject == "empty_retrieval":
            research = research.model_copy(update={
                "retrieval": RetrievalResult(web_error="injected: retrieval result discarded"),
                "confidence": "LOW", "reasons": research.reasons + ["injected: retrieval result discarded"]})
        agents.append({"agent": "researcher", "confidence": research.confidence, "reasons": research.reasons,
                       "corrected_from": research.corrected_from, "evidence": [c.term for c in research.retrieval.chunks],
                       "tool_calls": [c.model_dump() for c in research.tool_calls]})

        # --- Explainer -> Verifier, with at most one revision -----------------------------------
        draft = self.explainer.run(research, timer)
        self._log_draft(agents, draft, "draft")
        verdict = self.verifier.check(research, draft, timer)
        self._log_verdict(agents, verdict)
        revised = False
        if verdict.verdict == "revise":
            second = self.explainer.run(research, timer, revision_notes=verdict.issues, stage="revise")
            self._log_draft(agents, second, "revise")
            if second.result.status == "ok":  # an unusable second draft does not replace a usable first one
                revised = True
                draft = second
                verdict = self.verifier.check(research, draft, timer, stage="verify_revision")
                self._log_verdict(agents, verdict)

        result = self._final(research, draft, verdict)
        model = {"retries": draft.retries, "revised": revised, **draft.model_stats}
        try:
            model = {**self.backend.info(), **model}
        except Exception:  # pragma: no cover - info is best effort
            model["backend"] = self.backend.name
        error = result.message if result.status in ("model_timeout", "model_error") else None
        return finish(result, research.retrieval, result.status, research.request.char_count, error=error, model=model)

    @staticmethod
    def _log_draft(agents: list[dict], d: DraftHandoff, step: str) -> None:
        agents.append({"agent": "explainer", "step": step, "status": d.result.status, "retries": d.retries,
                       "confidence": d.confidence, "reasons": d.reasons})

    @staticmethod
    def _log_verdict(agents: list[dict], v: VerifierVerdict) -> None:
        agents.append({"agent": "verifier", "verdict": v.verdict, "confidence": v.confidence, "issues": v.issues,
                       "checks": [c.model_dump() for c in v.checks]})

    @staticmethod
    def _final(research: ResearchHandoff, draft: DraftHandoff, verdict: VerifierVerdict) -> ExplainResult:
        req = research.request
        if verdict.verdict == "reject":
            card = DefinitionCard(term=req.text, plain_definition="", clinical_definition="") if req.mode == "word" else None
            return ExplainResult(mode=req.mode, status="not_found", card=card, grounded=False, low_confidence=True,
                                 message=verdict.issues[0] if verdict.issues else "the draft was rejected by the checker",
                                 confidence="LOW", issues=verdict.issues, corrected_from=research.corrected_from)
        confidence = lowest(research.confidence, draft.confidence, verdict.confidence)
        if verdict.verdict == "revise":  # still failing after the one allowed revision
            confidence = "LOW"
        issues = list(verdict.issues)
        if research.confidence != "HIGH":
            issues += [r for r in research.reasons if r not in issues]
        res = draft.result
        return res.model_copy(update={
            "confidence": confidence, "issues": issues, "corrected_from": research.corrected_from,
            "low_confidence": res.low_confidence or confidence == "LOW"})
