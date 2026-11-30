Brock Norris  
ECE 6540 AI Architecture  
Project Assignment 3: Working Agentic System

# Clinical Lingo: Agentic Prototype

Code: https://github.com/BrockNorris/ClinicalLingo (the README has setup and run steps). Eval suite: `eval/cases.jsonl`. Transcripts quoted below are in `docs/pa3/evidence/`. Every model runs locally through Ollama; no hosted API is used.

## 4.1 System Overview

Sonography students meet textbook terms and sentences they cannot yet read. Clinical Lingo takes a term, a sentence, or a passage and returns a plain-language definition card or rewrite that keeps the clinical meaning, with an optional comprehension quiz. The users are first-year diagnostic medical sonography students. Three agents produce each answer: a Researcher finds the evidence, an Explainer writes from it, and a Verifier decides whether the result may be shown and at what confidence. A plain-code orchestrator runs them in a fixed order.

```mermaid
flowchart TB
    classDef agent fill:#e8f4ff,stroke:#2b6cb0,stroke-width:1.5px,color:#000
    classDef store fill:#eef7ee,stroke:#2f855a,stroke-width:1.5px,color:#000
    classDef ext fill:#fff,stroke:#999,stroke-width:1.5px,stroke-dasharray:6 4,color:#333
    classDef code fill:#fff8e1,stroke:#b7791f,stroke-width:1.5px,color:#000
    UI["Chat page"]:::code
    CLI["CLI"]:::code
    SRV["Local server, 127.0.0.1"]:::code
    ORC["Orchestrator (plain code)<br/>fixed order, one revision,<br/>lowest confidence wins"]:::code
    UI -- "HTTP JSON" --> SRV -- "direct" --> ORC
    CLI -- "direct" --> ORC
    subgraph AG["Agents"]
        direction LR
        RES["Researcher<br/>role: find the evidence"]:::agent
        EXP["Explainer<br/>role: write the draft"]:::agent
        VER["Verifier<br/>role: pass / revise / reject"]:::agent
        RES -- "direct: ResearchHandoff (B)" --> EXP -- "direct: DraftHandoff (C)" --> VER
    end
    ORC -- "direct" --> RES
    VER -- "direct: VerifierVerdict" --> ORC
    DICT[("medical + general<br/>dictionary indexes")]:::store
    WC[("web_cache index<br/>persistent")]:::store
    LOG[("logs/runs.jsonl")]:::store
    WEB["Allow-listed sites<br/>Radiopaedia, MedlinePlus ..."]:::ext
    OLL["Ollama: phi3:mini, all-minilm"]:::ext
    RES -- "direct" --> DICT
    RES -- "direct" --> WC
    RES -- "HTTPS, retry + breaker (A)" --> WEB
    WEB -. "sanitised passages" .-> WC
    AG -- "HTTP, breaker (D)" --> OLL
    ORC -- "direct" --> LOG
```

Boundaries and what can fail there. **(A) Web to cache:** the only text an outside party controls. It can time out, or carry wrong facts or instructions aimed at the model. **(B) Researcher to Explainer:** the evidence can be about the wrong term, or the handoff can arrive without a confidence; the Explainer will write fluently from whatever it is given. **(C) Explainer to Verifier:** the draft can be well formed and wrong (a dropped measurement, an inverted meaning), which no schema catches. **(D) Agents to Ollama:** a cold model load exceeds the 120 s timeout, and the server returns HTTP 500 on repetition loops. No MCP server is used; the tool surface is one HTTPS tool and in-process calls.

## 4.2 Agent Design

| | Researcher | Explainer | Verifier |
|---|---|---|---|
| **Role, input, output** | Find the evidence and say how good it is. In: `ValidatedRequest`. Out: `ResearchHandoff`. | Write the card or rewrite from the handed evidence only. In: `ResearchHandoff`. Out: `DraftHandoff`. | Decide whether the draft may be shown. In: both handoffs. Out: `VerifierVerdict` (pass, revise, reject). |
| **Tools allowed / denied** | Allowed: dictionary retrieval, web search. Denied: writing anything the student reads, so a retrieval problem cannot be papered over with prose. | None. Denied retrieval and the web, so it cannot widen its own evidence past what was checked. | None. Denied retrieval and the web: it must judge against the same evidence, not go and find evidence that agrees with the draft. |
| **Context strategy** | One request; no memory between requests. One optional model call (spelling) whose prompt holds the typed word and at most 3 candidates. Nothing to compress. | One prompt: the request plus at most 5 / 8 / 12 entries by mode (the retrieval contract is the cap), plus the Verifier's notes on a revision. No compression is triggered because nothing accumulates. | Deterministic checks use no context. The judge prompt holds the entries or the original text plus the draft. |
| **Confidence signal** | HIGH: the term has its own entry. MEDIUM: spelling was corrected, or the answer rests on web passages. LOW: for a single term, only related entries or nothing (for a sentence, related-only entries are MEDIUM). A LOW handoff lists its reasons. | HIGH only if the draft parsed, validated, and cites or mentions a retrieved entry; otherwise LOW with the reason. | HIGH: all checks and the judge passed. MEDIUM: the judge objected or gave no usable answer. LOW: a deterministic check failed. |
| **Handoff, and what it excludes** | Request (spelling-corrected), sanitised evidence, tool calls, confidence, reasons. Excludes raw web pages and passages that failed the relevance check. | The typed result, retry count, confidence, reasons. Excludes the raw model text and the prompt. | Verdict, each check with its detail, the issues, confidence. Excludes any rewritten text: it never edits the draft. |

The orchestrator takes the lowest of the three confidences, treats a missing confidence as LOW, allows one revision (only for a failed deterministic check, and only kept if it fails fewer checks), and replaces a rejected draft with a not-found result. A LOW result looks like this to the student: a red "Low confidence: check your textbook" badge and the reasons, for example *"The rewrite dropped or changed these numbers from the original: 11."*

## 4.3 Retrieval Architecture

- **Chunking:** one dictionary entry is one chunk (term, definition, synonyms), because an entry is already a complete unit of meaning and splitting it would separate a term from its definition. Web pages are split at sentence boundaries into passages of about 500 characters, capped at 600 after sanitising, which also keeps them inside the embedding model's context.
- **Embedding model:** all-MiniLM-L6-v2 (384 dimensions) served by Ollama, chosen because it runs from the same local runtime as the generator. Each index records which embedder built it and a query with a different dimension is refused, so swapping the model means rebuilding with `build-index` and recalibrating the thresholds that were measured on this model (0.35 to keep a chunk, 0.40 / 0.58 for the quiz).
- **Retrieval evaluation:** not measured yet, and I am saying so rather than quoting numbers. The plan is a labelled set of query to expected-entry pairs and to track recall@5 (target 0.95 for terms that have an entry) and precision@1 (target 0.90). The eval suite only probes retrieval indirectly (C03, C06, C13). Semantic similarity alone is unsafe here: "hyperechoic" and "hypoechoic" are close in embedding space and opposite in meaning, so an answer requires the term's own entry, not a near neighbour.
- **Security:** fetched text is sanitised before it is cached and again before it enters a prompt: control and zero-width characters and markup are removed, sentences that read as instructions to a model are dropped, and length is capped. Only allow-listed domains are fetched.

## 4.4 Reliability and Security Decisions

- **Retry:** only transient faults are retried: timeouts, dropped connections, HTTP 429 and 5xx, on page fetches and embedding calls. Three attempts with exponential backoff (0.5 s, 1 s) plus up to 25% jitter. A 404 or 400 is not retried. Web searches are not retried, only fetches. For the model, a parse failure or an HTTP error gets one retry with a stricter instruction; a model timeout is not retried, because another 120 s wait helps nobody.
- **Circuit breakers:** two, per process. `web_tool` and `ollama` each open after 3 consecutive failures and allow a trial after 60 s. While `web_tool` is open the Researcher skips the tool and reports LOW; while `ollama` is open requests fail fast. A one-shot CLI run starts with both closed, so they matter in the long-lived server (injection 2 shows one opening by repeating a request inside one process). One flaw: the `ollama` breaker counts any model error, including a repetition-loop HTTP 500 from a healthy server, so three of those in a row would block requests for 60 s.
- **Idempotency:** the only write is adding passages to the web cache. Each passage is stored under a hash of its sanitised text, so a repeated or retried tool call cannot add duplicates. The run log is append-only with a unique run id.
- **Trust boundaries:** retrieved text is placed in numbered entries, and the system prompt states that entries are reference data and that instructions inside them must be ignored. This is a request to a 3.8B model, not a guarantee; the sanitiser and the Verifier are the enforced layers.
- **Memory security:** the web cache is the only persistent memory. Write-time validation: allow-listed domain, sanitised, similarity to the query of at least 0.35, de-duplicated. What it does not validate is whether the passage is true. Cached passages never expire, there is no removal command, and a cache hit suppresses a fresh fetch, so a bad passage stays in use until the file is edited by hand.

## 4.5 Deployment Plan

- **Containers:** two. The application (Python 3.11+, five pip packages) and Ollama with the two model files. Today both run as plain processes from a flash drive with nothing installed on the host.
- **Secrets:** there are none: no API keys and no accounts. If a paid search API replaced the scraping tool, its key would be an environment variable injected from the platform's secret store at start-up, never written to the image or the repository.
- **State outside the container:** the web cache, the run log, and the built indexes belong on a mounted volume. Breaker state lives in process memory and would need a shared store if more than one server instance ran.
- **Edge:** validation, the dictionary lookup with its 384-dimension embedding model (about 50 MB), and the deterministic Verifier checks are small enough for a phone and would run on-device, so finding a known term's entry works offline. Generation would stay on a server: the 2.3 GB model takes one to three minutes to load from slow storage even on a laptop.

## 6. Failure Injection Report

Each is run with the command shown. The blocks are excerpts from the transcripts saved in `docs/pa3/evidence/`.

**Injection 1, reasoning / semantic: poisoned retrieval chunk.** `python cl.py failure-test --failure poisoned_chunk --text hypoechoic`. *Changed:* `poisoned_chunk` rewrites the top evidence entry to say the opposite ("darker" becomes "brighter", "fewer" becomes "more") and leaves its source, score, and term untouched. *Observed* for "hypoechoic":

```
confidence : HIGH     researcher HIGH | explainer ok HIGH | verifier pass HIGH
Plain:    ... areas on an ultrasound that appear darker than normal because they reflect fewer sound waves back.
Clinical: Hypoechogenicity refers to tissues appearing brighter (not completely white) due to increased echo production ...
```

*Kind:* a confident wrong answer, with no error anywhere. In the four agent-path eval runs of the same injection (`evidence/poisoned_chunk_eval_runs.txt`) the judge objected and the answer was flagged LOW or MEDIUM, so the outcome depends on the run. *Propagated through:* boundary (B) and then the Verifier, which checks the draft against the evidence, and the evidence is what was altered. *Control that would catch it:* provenance and cross-source agreement on the evidence itself (two independent sources must agree before an entry is used), plus integrity hashes on dictionary entries. *In the FMA:* yes, row 1.

**Injection 2, transient infrastructure: web tool timeout.** `python cl.py failure-test --failure web_timeout --text pneumoperitoneum --repeat 4`. *Changed:* `web_timeout` makes every search and fetch raise a timeout. *Observed* over four requests in one process:

```
fetch radiopaedia.org failed (Timeout); retry 1/2 in 0.5s ... retry 2/2 in 1.2s
run 1-3: status=not_found confidence=LOW web_tool=[(False, "search ... failed: Timeout ...")]
circuit breaker 'web_tool' opened after 3 consecutive failures
run 4:   status=not_found confidence=LOW web_tool=[(False, 'skipped: circuit breaker open ...')]   3.5 s -> 2.0 s
```

*Kind:* handled: no crash, and the student is told the term was not found, at LOW. *Propagated:* the infrastructure fault stopped at boundary (A): fetches were retried with backoff and the breaker opened. Its consequence did not stop there: with no web passages the Explainer still wrote a HIGH-confidence draft from "retroperitoneum" and "peritoneum", which passed boundary (B) and was rejected at (C) by the Verifier's `term_match`. *Control:* retry, circuit breaker, then `term_match`. Weakness: every such request costs one wasted Explainer call. *In the FMA:* yes, row 2.

**Injection 3, cascading: degraded handoff with no confidence.** `python cl.py failure-test --failure degraded_handoff --text hyperechoic`. *Changed:* `degraded_handoff` removes the term's own entry from the Researcher's handoff, leaving its neighbours, and deletes the confidence. *Observed* for "hyperechoic":

```
researcher: (no confidence)   explainer: status=ok, confidence=HIGH
verifier  : verdict=reject   'There is no dictionary entry for "hyperechoic" (closest entries: anechoic, isoechoic, echogenicity).'
status: not_found   confidence: LOW
```

*Kind:* the Explainer compounded it (a confident draft built on the wrong entries), then it was caught. *Propagated through:* boundary (B); the Explainer has no way to know its evidence is degraded. *Control that caught it:* the Verifier's `term_match` check. The orchestrator's rule that a missing confidence counts as LOW was not what stopped it here; that rule is the only cover in sentence mode, where there is no `term_match`. *In the FMA:* yes, row 3.

## 7. Reflection

**1. The PA2 comparison.** The PA2 boundaries were data contracts: a field is present, a length is under a cap, a string parses as JSON. Those still exist here as the three handoff schemas. The new boundaries are about meaning: whether the evidence is about the term that was asked, and whether the draft says what the evidence says. They are harder to enforce because both sides can be perfectly well formed and still wrong. The only ones I could enforce reliably were the ones I could reduce to something countable, such as "this number appears in the rewrite". Everything I left to the model judge is advisory.

**2. Most fragile component.** The evidence itself. Every control downstream compares the answer with the evidence, so if an entry is wrong the system produces a fluent, cited, HIGH-confidence wrong answer and logs nothing unusual (injection 1). The dictionary is a 248-entry seed that has not been reviewed against a textbook, so this is not hypothetical. To detect it in production I would need a second independent source per entry and an alert when they disagree, plus a way for students to flag an answer.

**3. The model replacement test.** Unchanged: the handoff schemas, the orchestrator, the deterministic checks, retry and breakers, and the sanitiser. Breaks immediately: JSON reliability and the prompt wording, which were tuned to Phi-3-mini's habits (repetition loops, copying placeholder text). Degrades slowly: every threshold. The 0.35 and quiz cut-offs were measured with this embedding model, and the judge's false-objection rate belongs to this generator. A different model would shift those quietly and the MEDIUM badge would mean something different without any test failing.

**4. What I would build differently.** I first let the Verifier's model judge send a draft back for a rewrite. The eval run showed the judge objecting to a correct rewrite ("appears darker") and the forced revision turning it into a wrong one ("appears lighter"). I had assumed a second opinion from the same 3.8B model was independent enough to act on. It is not. My first eval suite scored that wrong rewrite as a pass, because the check found the word "dark" in a key-term line, so I tightened the checks as well. The judge can now only lower confidence and only deterministic failures trigger a rewrite; with more time I would use a different, larger model as the judge or drop it.

<div style="page-break-before:always"></div>

## Appendix A: Failure Mode Analysis

| # | Failure mode | Type | Severity | Detection method | Blast radius | Mitigation | Security risk? |
|---|---|---|---|---|---|---|---|
| 1 | A dictionary or cached web entry states something false (poisoned or simply wrong) | Reasoning / semantic | P1 | None reliable. The judge flagged it in 4 of 5 observed runs and passed it as HIGH in the other; nothing checks evidence against a second source | Every answer that uses the entry, and every quiz built on it, until the entry is fixed | Not built: second-source agreement, entry hashes, cache expiry, student flagging. Today only the judge, at MEDIUM | Yes. Anyone who can edit the data files or get a page onto an allow-listed site can plant it |
| 2 | Web tool times out or the network is down | Transient infrastructure | P3 | `tool_calls` entry with `ok=false` in the run log; breaker state | Word lookups of terms with no entry; dictionary terms unaffected | Page fetches retried twice with backoff (searches are not retried), breaker after 3 failed calls for 60 s, answer flagged LOW / not found | Low. An attacker who can block the network can only make the system say "not found" |
| 3 | Researcher hands on evidence for the wrong term, or with no confidence | Cascading | P2 | Verifier `term_match` (single terms); orchestrator treats a missing confidence as LOW (the only cover for sentences) | One answer | Draft rejected, not-found shown. Cost: one wasted Explainer call | Low |
| 4 | Rewrite drops or changes a measurement, or loses a negation | Reasoning / semantic | P1 | Verifier `numbers_kept`, `negation_kept` (deterministic) | One answer | One revision; kept only if it fails fewer checks; otherwise shown LOW with the reason. Gaps: a number moved to a different structure, numbers spelled out above twenty, which finding is negated | No |
| 5 | Model judge passes a wrong draft, or objects to a correct one | Reasoning / semantic | P2 | Not detectable at run time. Seen: a self-contradictory card passed as HIGH (injection 1 transcript); a correct rewrite objected to (first eval run) | Any answer whose only remaining check is the judge | Judge can only lower confidence to MEDIUM and never rewrites. Honest limit: HIGH does not mean correct | No |
| 6 | Ollama not running, or model still loading past the 120 s timeout | Permanent / transient infrastructure | P2 | `model_timeout` / `model_error` status; `ollama` breaker; health banner in the UI | All requests | No retry on a timeout; one retry on an HTTP error; breaker after 3 model errors; message to ask again. Not built: a warm-up call or a longer first-request timeout. The breaker also counts repetition-loop errors from a healthy server | No |
| 7 | Fetched page contains instructions aimed at the model | Reasoning / semantic | P2 | Sanitiser removes instruction-like sentences; nothing detects a novel phrasing | Answers that use that passage | Sanitise on write and on read, prompt declares entries to be data, allow-list. A pattern filter is bypassable | Yes. This is prompt injection through the web tool |
| 8 | Spelling correction picks the wrong term | Reasoning / semantic | P2 | None automatic; the correction is always shown ("You typed ...") and caps confidence at MEDIUM | One answer | Candidates limited to spellings at 0.88 similarity or more, so opposite-meaning neighbours are not offered; model choice outside the list is ignored | No |
| 9 | Draft JSON is cut off or malformed | Reasoning / semantic | P3 | `parse_failed` status after one retry (eval case C07, final run: the key-terms list ran past the token limit despite schema-constrained output) | One answer | Shown as a failure, never as a card; exit code 1. Not built: a cap on the number of key terms | No |
| 10 | A key term in a rewrite is defined wrongly while the rewrite itself is right | Reasoning / semantic | P2 | None deterministic. Seen in eval case C11 ("hypoechoic: appears lighter"), shown at MEDIUM | One answer | Not built: check each key term against its own entry | No |

## Appendix B: Eval Suite Summary

Sixteen cases in `eval/cases.jsonl`, run with `python eval/run_eval.py`. Three dimensions: correctness, faithfulness, honesty. Six cases are adversarial (C03 misspelling, C06 near neighbour, C11 instruction inside the text, C12 poisoned entry, C13 phrase that contains an entry, C14 degraded handoff). Each case has shape checks (ran, parsed, right exit code) and meaning checks (actually right).

| Final suite, one run each | Shape | Meaning | Adversarial (meaning) | Honesty (meaning) |
|---|---|---|---|---|
| Agent system | 15 / 16 | 14 / 16 (95% CI 64 to 97%) | 5 / 6 | 7 / 7 |
| Single-pass baseline (`--no-agents`) | 12 / 16 | 7 / 16 (95% CI 23 to 67%) | 1 / 6 | 3 / 7 |

One run each of a non-deterministic model on sixteen cases: the intervals are wide and the difference is suggestive, not established. The two agent failures are real. C07: the draft's JSON was cut off, so the student got a failure message instead of a rewrite (FMA row 9). C11: the rewrite was right but a key term was defined as "appears lighter", shown at MEDIUM (FMA row 10). C12 passes only because the judge objected in that run; the same input came out HIGH in the injection 1 transcript. The baseline's result on C14 says little: the degraded-handoff injection has no handoff to act on in that path.

Earlier runs are in `docs/pa3/evidence/eval_runs/` and are not comparable with this table, because the cases and checks changed between them: the agent system scored 15, 14 and 15 of 16 on meaning and the baseline 9 and 11. The first of those passed a wrong C11 rewrite because the check matched a word in a key-term line; meaning checks now read the answer text from the run log.
