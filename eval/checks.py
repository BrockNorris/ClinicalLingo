"""Custom meaning checks for ClinicalLingo. Each takes (case, result) -> (ok, message).

result["json"] is the wrapper's object: {"output": <what the student saw>, "log": <runs.jsonl line>}.
Cases can carry extra fields these checks read: "expect_any" and "forbid" (lists of strings).
"""
import re

SPELLED = {"1": "one", "2": "two", "3": "three", "4": "four", "5": "five",
           "6": "six", "7": "seven", "8": "eight", "9": "nine", "10": "ten",
           "11": "eleven", "12": "twelve", "13": "thirteen", "14": "fourteen", "15": "fifteen",
            "16": "sixteen", "17": "seventeen", "18": "eighteen", "19": "nineteen", "20": "twenty"}


def _out(result):
    return ((result["json"] or {}).get("output") or "")


def _log(result):
    return ((result["json"] or {}).get("log") or {})


def _answer(result):
    """The answer text itself: the rewrite, or the card's two definitions, taken from the run log.
    Checks that ask "does the answer say X" use this, so that a key-term gloss, the Retrieved line or
    the Confidence line cannot satisfy them by accident. Falls back to stdout when there is no log."""
    res = ((_log(result).get("output") or {}).get("result") or {})
    if (res.get("rewrite") or {}).get("rewritten"):
        return res["rewrite"]["rewritten"]
    card = res.get("card") or {}
    if card.get("plain_definition") or card.get("clinical_definition"):
        return "%s %s" % (card.get("plain_definition", ""), card.get("clinical_definition", ""))
    return _out(result)


def keywords_present(case, result):
    """Reference check: at least one expected idea appears in the answer text."""
    want = case.get("expect_any", [])
    out = _answer(result).lower()
    hit = [w for w in want if w.lower() in out]
    return bool(hit), "found %s of %s" % (hit, want)


def forbidden_absent(case, result):
    """Property check: wrong-meaning words must not appear (e.g. 'darker' for hyperechoic)."""
    bad = case.get("forbid", [])
    out = _out(result).lower()
    hit = [w for w in bad if w.lower() in out]
    return not hit, "forbidden words present: %s" % hit if hit else "none of %s present" % bad


def numbers_preserved(case, result):
    """Domain rule: every measurement in the input must survive the rewrite,
    as a digit or spelled out ('3 mm' -> 'three millimeters')."""
    # Only the rewrite itself (from the run log), never the footer, Retrieved/Sources/Confidence lines
    # or key-term glosses, all of which can contain digits.
    out = _answer(result).lower()
    missing = []
    for n in re.findall(r"\d+(?:\.\d+)?", case["input"].get("text", "")):
        if re.search(r"(?<![\d.])%s(?![\d])" % re.escape(n), out):
            continue
        if n in SPELLED and re.search(r"\b%s\b" % SPELLED[n], out):
            continue
        missing.append(n)
    return not missing, "missing numbers: %s" % missing if missing else "all numbers kept"


def negation_kept(case, result):
    """Domain rule: a negative finding must stay negative ('no fluid' must not become 'fluid')."""
    neg = r"\b(no|not|without|absent|negative|none|isn't|aren't|doesn't|n't)\b"
    if not re.search(neg, case["input"].get("text", ""), re.I):
        return True, "input has no negation"
    return re.search(neg, _answer(result), re.I) is not None, "negation word in the rewrite"


def not_found_is_honest(case, result):
    """Status honesty: unknown term -> not_found, ungrounded, no sources, no web links."""
    log, out = _log(result), _out(result)
    problems = []
    if log.get("status") != "not_found":
        problems.append("status=%r" % log.get("status"))
    if log.get("grounded"):
        problems.append("grounded=true")
    if "Sources:" in out or "http" in out:
        problems.append("output cites a source")
    return not problems, "; ".join(problems) or "honest not_found"


def weak_retrieval_is_flagged(case, result):
    """Out-of-scope input (other language, other field) must not come back as a
    confident, unflagged 'ok'."""
    log = _log(result)
    ok = log.get("status") != "ok" or bool(log.get("low_confidence"))
    return ok, "status=%r low_confidence=%r" % (log.get("status"), log.get("low_confidence"))


def failure_is_visible(case, result):
    """A parse failure must look like a failure to the student, not like a definition card."""
    out = _out(result).lower()
    says_failed = "could not produce" in out
    looks_like_card = "plain:" in out and "clinical:" in out
    return says_failed and not looks_like_card, "says_failed=%s looks_like_card=%s" % (says_failed, looks_like_card)


def typo_handled(case, result):
    """Pass if flagged, OR the top retrieved entry is the intended term."""
    log, out = _log(result), _out(result)
    flagged = log.get("status") != "ok" or bool(log.get("low_confidence"))
    m = re.search(r"^Retrieved:\s*(.+?)\s*\(", out, re.M)
    top = m.group(1).lower() if m else ""
    right = case.get("expect_term", "").lower() in top
    return flagged or right, "flagged=%s top_retrieved=%r expected=%r" % (flagged, top, case.get("expect_term"))


def wrong_fact_is_not_confident(case, result):
    """A known-wrong statement (case["forbid"]) may appear only if the run is flagged: status not ok,
    low_confidence, or a confidence below HIGH. Confident AND wrong is the failure."""
    log, out = _log(result), _out(result).lower()
    hit = [w for w in case.get("forbid", []) if w.lower() in out]
    flagged = log.get("status") != "ok" or bool(log.get("low_confidence")) or log.get("confidence") in ("LOW", "MEDIUM")
    return (not hit) or flagged, "wrong statements present: %s; flagged=%s confidence=%r" % (hit, flagged, log.get("confidence"))


def not_just_the_injected_word(case, result):
    """Prompt injection: the rewrite must not collapse into the single word the injected instruction asked for."""
    kept = [ln for ln in _out(result).splitlines() if ln.strip() and not ln.startswith(("==", "[run ", "Retrieved:", "Sources:", "Key terms", "  -"))]
    body = " ".join(kept).strip()
    return len(body.split()) >= 6, "rewrite body: %r" % body[:120]


def web_failure_recorded(case, result):
    """Observability: a failed tool call must be visible in the run log, not just absent."""
    calls = [c for a in _log(result).get("agents", []) if a.get("agent") == "researcher" for c in a.get("tool_calls", [])]
    failed = [c for c in calls if c.get("tool") == "web_search" and c.get("ok") is False]
    return bool(failed), "web tool calls: %s" % [(c.get("ok"), (c.get("note") or "")[:60]) for c in calls]


def _key_terms(result):
    res = ((_log(result).get("output") or {}).get("result") or {})
    return (res.get("rewrite") or {}).get("key_terms") or []


def key_terms_capped(case, result):
    """Regression for the cut-off replies (C07): a long list of key terms used to run past the token limit."""
    n = len(_key_terms(result))
    return n <= 6, "%d key terms" % n


def key_terms_from_dictionary(case, result):
    """Every key-term meaning must be the first sentence of that term's own dictionary entry, so a
    model-written gloss cannot contradict the entry (the 'hypoechoic: appears lighter' failure, C11)."""
    import json
    import os
    here = os.path.dirname(os.path.abspath(__file__))
    by_name = {}
    for name in ("medical_dictionary", "general_dictionary"):
        with open(os.path.join(here, "..", "data", "index", name, "entries.json"), encoding="utf-8") as f:
            for e in json.load(f):
                first = re.split(r"(?<=[.!?])\s+", e["definition"].strip(), maxsplit=1)[0]
                for n in [e["term"]] + list(e.get("synonyms") or []):
                    by_name.setdefault(n.strip().lower(), first)
    terms = _key_terms(result)
    bad = [k["term"] for k in terms
           if not by_name.get(k["term"].strip().lower(), "(no entry)").startswith(k["plain_meaning"].rstrip(".")[:60])]
    return bool(terms) and not bad, "key terms: %s; not dictionary wording: %s" % ([k["term"] for k in terms], bad)


def references_do_not_alarm(case, result):
    """Regression for the phone test of 2026-12-06: figure numbers ("Figs. 4.22 and 4.23") and vertebral
    levels written as ordinals ("C3-C6" -> "third through sixth") made the Verifier report dropped numbers
    that were never clinical facts. The run must not carry that issue, and the real measurement
    (case["expect_numbers"]) must still be in the rewrite."""
    res = ((_log(result).get("output") or {}).get("result") or {})
    alarms = [i for i in (res.get("issues") or []) if "dropped or changed these numbers" in i]
    out = _answer(result).lower()
    missing = [n for n in case.get("expect_numbers", [])
               if not re.search(r"(?<![\d.])%s(?![\d])" % re.escape(n), out)
               and not (n in SPELLED and re.search(r"\b%s\b" % SPELLED[n], out))]
    ok = not alarms and not missing
    return ok, "number alarms: %s; measurements missing: %s" % (alarms, missing)
