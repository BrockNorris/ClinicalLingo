"""Readiness check shared by `doctor` and the UI server's /api/health."""
from __future__ import annotations

import requests

from .config import EMBED_MODEL, GEN_MODEL, INDEX_DIR, MEDICAL_DICT_PATH, WEB_CACHE_DIR, ollama_base_url


def check(model: str | None = None) -> dict:
    url = ollama_base_url()
    out: dict = {
        "ollama_url": url, "ollama_ok": False, "ollama_error": None, "n_models": 0, "models": {},
        "dictionary": MEDICAL_DICT_PATH.exists(),
        "index": (INDEX_DIR / "medical_dictionary" / "vectors.npy").exists(),
        "web_cache": (WEB_CACHE_DIR / "entries.json").exists(),
    }
    try:
        tags = requests.get(f"{url}/api/tags", timeout=5).json().get("models", [])
        names = [m["name"] for m in tags]
        out["ollama_ok"], out["n_models"] = True, len(names)
        for want in (model or GEN_MODEL, EMBED_MODEL):
            out["models"][want] = any(n == want or n.startswith(want + ":") or n.split(":")[0] == want
                                      for n in names)
    except Exception as e:  # noqa: BLE001 - any failure here means "not reachable"
        out["ollama_error"] = str(e)
    out["ready"] = bool(out["ollama_ok"] and all(out["models"].values()) and out["index"])
    return out
