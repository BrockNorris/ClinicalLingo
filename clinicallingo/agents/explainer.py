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

from ..config import USE_JSON_SCHEMA
from ..contracts import DraftHandoff, ExplainResult, Prompt, ResearchHandoff
from ..inference.backend import ModelBackend, ModelError, ModelTimeout
from ..postprocess import to_result
from ..prompts import build_prompt
from ..runlog import StageTimer

log = logging.getLogger("clinicallingo.agents.explainer")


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

        if result.status == "ok" and result.grounded:
            confidence = "HIGH"
        else:
            confidence = "LOW"
            reasons.append("the draft does not cite or mention any retrieved entry" if result.status == "ok"
                           else f"no usable draft ({result.status})")
        return DraftHandoff(result=result, retries=retries, model_stats=stats, confidence=confidence, reasons=reasons)
