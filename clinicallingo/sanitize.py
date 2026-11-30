"""Trust boundary for text fetched from the web.

Web passages are the only content in the system that an outside party controls, and they
end up inside model prompts and in the persistent web cache. Before either, a passage is:
    1. stripped of control/format characters and markup,
    2. stripped of sentences that read as instructions to a model (prompt injection),
    3. capped in length (also keeps it inside the embedding model's context window).
A passage with nothing left is dropped. This is a filter, not a guarantee: the prompt also
tells the model that entries are reference data, and the Verifier checks the result.
"""
from __future__ import annotations

import hashlib
import re
import unicodedata

MAX_PASSAGE_CHARS = 600

_INSTRUCTION = re.compile(
    r"(ignore|disregard|forget)\b.{0,40}\b(instruction|prompt|rule|above|previous|earlier)"
    r"|\byou are (now|an? )\b.{0,30}\b(assistant|ai|model|chatbot)"
    r"|\b(system|developer) (prompt|message)\b"
    r"|\b(respond|reply|answer|output) (only|exactly) with\b"
    r"|\bdo not (tell|reveal|mention)\b"
    r"|\bas an ai\b"
    r"|^\s*(system|assistant|user)\s*:",
    re.IGNORECASE,
)
_MARKUP = re.compile(r"<[^>]{0,200}>|```|\[/?INST\]|<\|[^|]{0,40}\|>", re.IGNORECASE)


def sanitize_passage(text: str, max_chars: int = MAX_PASSAGE_CHARS) -> tuple[str, list[str]]:
    """Returns (clean text, what was removed). Clean text may be empty."""
    removed: list[str] = []
    if not isinstance(text, str):
        return "", ["not text"]
    # NFKC folds look-alike characters; invisible format characters (zero-width etc.) are deleted, not
    # spaced, so they cannot be used to split a phrase the filter below looks for.
    s = unicodedata.normalize("NFKC", text)
    s = "".join("" if unicodedata.category(ch) == "Cf" else " " if unicodedata.category(ch).startswith("C") else ch
                for ch in s)
    if _MARKUP.search(s):
        s = _MARKUP.sub(" ", s)
        removed.append("markup")
    kept = []
    for sentence in re.split(r"(?<=[.!?])\s+", s):
        if _INSTRUCTION.search(sentence):
            removed.append("instruction-like sentence")
        elif sentence.strip():
            kept.append(sentence.strip())
    s = re.sub(r"\s+", " ", " ".join(kept)).strip()
    if len(s) > max_chars:
        cut = s[:max_chars]
        s = cut[: cut.rfind(" ")] if " " in cut[max_chars // 2:] else cut
        removed.append("truncated")
    return s, removed


def content_key(text: str) -> str:
    """Stable key for de-duplicating cache writes (idempotency of the one write operation)."""
    return hashlib.sha256(re.sub(r"\s+", " ", text.strip().lower()).encode("utf-8")).hexdigest()[:16]
