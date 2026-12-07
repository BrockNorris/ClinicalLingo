"""Advanced medical terms in a passage that the dictionary has no entry for.

The key-term list under a rewrite only holds terms that have a dictionary entry (their meanings are copied
from the entry). That leaves a silent gap: a passage full of terms the dictionary does not cover comes back
with almost no key terms and no sign that anything is missing. This module names the gap so the UI can say
"Not in the dictionary: odontoid, atlantoaxial, bifid" and offer to look each one up.

No model is involved. A word is listed only when BOTH hold:
  1. neither dictionary has it as a headword or synonym (singular or plural), and
  2. it is built like a technical medical word: a Greek or Latin combining form at its end ("-oid",
     "-itis", "-ectomy", "-axial") or at its start ("hepat-", "atlanto-", "pneumo-").
Everyday words, and plain anatomy words such as "neck", "spine" or "process", never match, which is the
point: the line should appear for the hard terms only. The cost is that it misses advanced terms with no
such form ("atlas", "axis", "ramus"). It is a pointer to a gap, not a list of every unknown word.
"""
from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path

from .config import GENERAL_DICT_PATH, MEDICAL_DICT_PATH

MAX_LISTED = 5
MIN_LEN = 5

_ENDINGS = (
    "oid", "oids", "itis", "osis", "oses", "iasis", "emia", "uria", "pathy", "ectomy", "otomy", "ostomy",
    "plasty", "scopy", "megaly", "algia", "penia", "cyte", "cytes", "stasis", "plasia", "ptosis", "rrhea",
    "rrhage", "ectasis", "ectasia", "centesis", "pexy", "tripsy", "phagia", "plegia", "pnea", "axial", "fid",
    "trophy", "genesis", "lysis", "cele", "oma", "omas", "omata",
)
_EAL = re.compile(r"(?:g|n|h|x|t)eal$")          # laryngeal, peritoneal, tracheal, coccygeal, popliteal
# Combining forms only (root + "o"), so the plain noun is not listed: "vertebrocostal" yes, "vertebrae" no.
_STARTS = (
    "hepato", "nephro", "cardio", "gastro", "spleno", "cholecysto", "choledocho", "cholangio", "pancreatico",
    "thyro", "cranio", "atlanto", "occipito", "vertebro", "arthro", "osteo", "chondro", "myelo", "neuro", "angio",
    "hemato", "lympho", "dermato", "pneumo", "broncho", "tracheo", "esophago", "entero", "retroperiton", "uretero",
    "urethro", "salpingo", "sterno", "cleido", "thoraco", "lumbo", "sacro", "ilio", "ischio", "spheno", "ethmo",
    "zygomatico", "laryngo", "pharyngo", "duodeno", "jejuno", "hydroneph",
)
_MIN_LEN_FOR_START = 8
# Ordinary words that happen to end like a medical one.
_NOT_MEDICAL = frozenset("""avoid avoids devoid android asteroid tabloid paranoid humanoid analysis aroma diploma
    genesis trophy congeal comma""".split())
_WORD = re.compile(r"[A-Za-z]+")


@lru_cache(maxsize=1)
def _dictionary_names(medical: Path = MEDICAL_DICT_PATH, general: Path = GENERAL_DICT_PATH) -> frozenset[str]:
    names: set[str] = set()
    for path in (medical, general):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        for e in (data.get("entries", []) if isinstance(data, dict) else data):
            for name in [e.get("term", ""), *(e.get("synonyms") or [])]:
                names.update(w.lower() for w in _WORD.findall(name))
    return frozenset(names)


def looks_medical(word: str) -> bool:
    w = word.lower()
    if len(w) < MIN_LEN or w in _NOT_MEDICAL:
        return False
    if any(w.endswith(e) and len(w) >= len(e) + 2 for e in _ENDINGS) or _EAL.search(w):
        return True
    return len(w) >= _MIN_LEN_FOR_START and w.startswith(_STARTS)


def advanced_terms_without_entry(text: str, known: frozenset[str] | None = None, limit: int = MAX_LISTED) -> list[str]:
    """Words in `text`, in order of first appearance, that look like technical medical terms and have no
    dictionary entry. At most `limit` are returned."""
    known = _dictionary_names() if known is None else known
    out, seen = [], set()
    for word in _WORD.findall(text or ""):
        w = word.lower()
        if w in seen:
            continue
        seen.add(w)
        if w in known or w.rstrip("s") in known or w + "s" in known:
            continue
        if looks_medical(w):
            out.append(w)
            if len(out) >= limit:
                break
    return out
