"""Stage: Retrieval.  ValidatedRequest -> RetrievalResult.

Hybrid retrieval over three indexes, in priority order:
    1. medical_dictionary  (lexical whole-term hits score 1.0, then semantic hits)
    2. general_dictionary
    3. web_cache           (passages previously fetched by the web tool)

Web tool trigger (word mode only, and only when allowed): if the best
medical-dictionary score is below WEB_TRIGGER_SCORE and the web cache has no
usable passage, call the tool once, keep passages that pass the relevance
check, persist them into web_cache, and re-query.

Contract guarantees: len(chunks) <= top_k for the mode; every chunk.score >= MIN_SCORE;
coverage == best medical score (0.0 if none). Never raises for "nothing found";
web failures are reported in web_error, not raised.
"""
from __future__ import annotations

import logging
import re
from pathlib import Path

import numpy as np

from ..config import (MIN_SCORE, TOP_K_BY_MODE, WEB_CACHE_DIR, WEB_RELEVANCE_SCORE,
                      WEB_TRIGGER_SCORE)
from ..contracts import Chunk, RetrievalResult, ValidatedRequest
from ..sanitize import content_key, sanitize_passage
from .embedder import Embedder
from .index import Hit, VectorIndex

log = logging.getLogger("clinicallingo.retrieval")

_PRIORITY = {"medical_dictionary": 1.00, "general_dictionary": 0.90, "web_cache": 0.85}


def _to_chunk(hit: Hit, index_name: str) -> Chunk:
    e = hit.entry
    return Chunk(
        term=e["term"],
        text=e["definition"],
        source=e.get("source", index_name),
        score=max(-1.0, min(1.0, hit.score)),
        index_name=index_name,  # type: ignore[arg-type]
        synonyms=list(e.get("synonyms", []) or []),
    )


class Retriever:
    def __init__(
        self,
        embedder: Embedder,
        medical: VectorIndex,
        general: VectorIndex,
        web_cache: VectorIndex | None = None,
        web_tool=None,
        web_cache_dir: Path = WEB_CACHE_DIR,
    ):
        self.embedder = embedder
        self.medical = medical
        self.general = general
        self.web_cache = web_cache or VectorIndex("web_cache")
        self.web_tool = web_tool
        self.web_cache_dir = Path(web_cache_dir)

    # -- lexical pass ---------------------------------------------------------------
    def _lexical_hits(self, text: str, index: VectorIndex) -> list[Hit]:
        low = text.lower()
        hits = []
        for e in index.entries:
            names = [e["term"]] + list(e.get("synonyms", []) or [])
            for n in names:
                n = n.lower().strip()
                if len(n) < 3:
                    continue
                if re.search(r"(?<![a-z0-9])" + re.escape(n) + r"(?![a-z0-9])", low):
                    hits.append(Hit(1.0, e))
                    break
        return hits

    # -- main entry ------------------------------------------------------------------
    def retrieve(self, req: ValidatedRequest, allow_web: bool = True, force_web: bool = False) -> RetrievalResult:
        top_k = TOP_K_BY_MODE[req.mode]
        qvec = self.embedder.embed_one(req.text)

        candidates: dict[tuple[str, str], Chunk] = {}

        def consider(hit: Hit, index_name: str):
            c = _to_chunk(hit, index_name)
            key = (index_name, c.term.lower())
            if key not in candidates or candidates[key].score < c.score:
                candidates[key] = c

        # 1. lexical whole-term hits (exact matches are the most trustworthy evidence)
        lexical_terms: list[str] = []
        for idx, name in ((self.medical, "medical_dictionary"), (self.general, "general_dictionary")):
            for h in self._lexical_hits(req.text, idx):
                consider(h, name)
                if name == "medical_dictionary":
                    lexical_terms.append(h.entry["term"])

        # 2. semantic hits
        for idx, name in ((self.medical, "medical_dictionary"),
                          (self.general, "general_dictionary"),
                          (self.web_cache, "web_cache")):
            for h in idx.query(qvec, top_k=top_k, min_score=MIN_SCORE):
                consider(h, name)

        coverage = max((c.score for c in candidates.values() if c.index_name == "medical_dictionary"), default=0.0)
        cache_hit = any(c.index_name == "web_cache" for c in candidates.values())

        # 3. web tool, only when the dictionaries are weak (or the caller forces it)
        used_web, web_error, web_failed = False, None, False
        need_web = force_web or (req.mode == "word" and coverage < WEB_TRIGGER_SCORE and not cache_hit)
        if allow_web and need_web and self.web_tool is not None:
            used_web = True
            web_error, web_failed = self._fetch_into_cache(req.text, qvec)
            for h in self.web_cache.query(qvec, top_k=top_k, min_score=MIN_SCORE):
                consider(h, "web_cache")
        elif need_web and self.web_tool is None and allow_web:
            web_error = "web tool not configured"

        ranked = sorted(candidates.values(), key=lambda c: c.score * _PRIORITY[c.index_name], reverse=True)
        chunks = ranked[:top_k]
        log.info("retrieval: %d candidates -> %d chunks, coverage=%.2f, web=%s, cache_hit=%s",
                 len(candidates), len(chunks), coverage, used_web, cache_hit)
        return RetrievalResult(
            chunks=chunks,
            coverage=float(max(0.0, min(1.0, coverage))),
            used_web=used_web,
            web_error=web_error,
            web_failed=web_failed,
            lexical_hits=lexical_terms,
            web_cache_hit=cache_hit,
        )

    # -- web tool integration ------------------------------------------------------
    def _fetch_into_cache(self, term: str, qvec: np.ndarray) -> tuple[str | None, bool]:
        """Call the tool, relevance-filter its passages against the query, persist.
        Returns (note or None, failed). failed is True only when the tool call itself failed; an
        EmbedderError while embedding the passages is raised, because that is Ollama failing, not the web."""
        result = self.web_tool.lookup(term)
        failed = bool(getattr(result, "failed", False))
        if result.error and not result.chunks:
            log.warning("web tool: %s", result.error)
            return result.error, failed
        if not result.chunks:
            return "web tool returned no passages", failed

        # Write-time validation for the web cache (the system's only persistent memory): every passage is
        # sanitised, must be relevant to the query, and is stored once (content key), so a repeated or
        # retried tool call cannot add duplicates.
        cleaned = []
        for c in result.chunks:
            text, _removed = sanitize_passage(c.text)
            if len(text) >= 20:  # sanitising removed (nearly) everything -> not evidence
                cleaned.append((c, text))
        if not cleaned:
            return "web tool: no usable text after sanitising", False
        vecs = self.embedder.embed([t for _, t in cleaned])
        sims = vecs @ qvec
        # entries cached before content keys existed are keyed the way a new write would be
        known = {e.get("content_key") or content_key(sanitize_passage(e.get("definition", ""))[0])
                 for e in self.web_cache.entries}
        entries = []
        for (c, text), s in zip(cleaned, sims):
            key = content_key(text)
            if s >= WEB_RELEVANCE_SCORE and key not in known:  # relevance double-check + de-duplication
                known.add(key)
                entries.append({
                    "term": term, "definition": text, "synonyms": [],
                    "source": c.url, "domain": c.domain, "title": c.title,
                    "embed_text": text, "relevance_at_fetch": float(s), "content_key": key,
                })
        log.info("web tool: %d passages fetched, %d new and relevant >= %.2f",
                 len(result.chunks), len(entries), WEB_RELEVANCE_SCORE)
        if not entries:
            return result.error or f"web tool: {len(result.chunks)} passages fetched, none new and relevant", False
        self.web_cache.add(entries, self.embedder)
        try:
            self.web_cache.save(self.web_cache_dir)
        except OSError as e:  # cache persistence is best-effort
            log.warning("could not persist web cache: %s", e)
        return result.error, False
