Brock Norris  
ECE 6540 AI Architecture  
Final Project Submission

# Clinical Lingo: Final Agentic System

Code: https://github.com/BrockNorris/ClinicalLingo (README explains how to set it up and run it). The eval suite is `eval/cases.jsonl` and the transcripts I quote below are saved in `docs/pa3/evidence/` and `docs/final/evidence/`. Every model runs locally through Ollama, so no hosted API is used.

**What changed since PA3.** (1) A Reader screen was added, and text can now be captured on a phone with the phone's own text recognition and sent to it, which gives the system its first network exposure (sections 4.1, 4.4, 4.5 and FMA rows 13 to 16). (2) Key-term meanings under a rewrite are now copied from the dictionary and are no longer written by the model (FMA row 11). (3) Key terms are capped at six so replies stop getting cut off (FMA row 10). (4) The server loads the model when it starts so the first question doesn't time out (FMA row 7). (5) The eval suite went from 16 to 18 cases. (6) The first test with a real phone failed, and that failure is written up as a fourth entry in section 6. (7) A phone test with a passage outside what my dictionary covers exposed three problems (the fifth entry in section 6 and FMA rows 17 to 19). (8) I cross-checked the dictionary once against three trusted sites (reflection 2). (9) The eval suite has a nineteenth case. My session ran out of time for questions. Afterwards a few people asked how hard it would be to use this for another discipline, and reflection 3 answers that.

## 4.1 System Overview

Sonography students run into textbook terms and sentences that they can't fully understand yet. Clinical Lingo takes a term, a sentence, or a passage and gives back a plain-language definition card or rewrite that maintains the clinical meaning, and it can quiz the student on it afterwards. The users are diagnostic medical sonography students. Each answer is produced by three agents: a Researcher that finds the evidence, an Explainer that writes from that evidence, and a Verifier that decides if the result can be shown and how confident the system is in it. An orchestrator written in plain code runs them in a fixed order.

```mermaid
flowchart TB
    classDef agent fill:#e8f4ff,stroke:#2b6cb0,stroke-width:1.5px,color:#000
    classDef store fill:#eef7ee,stroke:#2f855a,stroke-width:1.5px,color:#000
    classDef ext fill:#f2f2f2,stroke:#666,stroke-width:1.5px,color:#000
    classDef planned fill:#fff,stroke:#999,stroke-width:1.5px,stroke-dasharray:6 4,color:#555
    classDef code fill:#fff8e1,stroke:#b7791f,stroke-width:1.5px,color:#000
    PH["Phone<br/>recognises text itself"]:::ext
    PH -- "HTTP, pairing code (E)" --> SRV
    UI["Chat page: Ask + Reader"]:::code
    CLI["CLI"]:::code
    SRV["Local server"]:::code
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
    WEB -- "sanitised passages" --> WC
    AG -- "HTTP, breaker (D)" --> OLL
    ORC -- "direct" --> LOG
    XS["Second-source check<br/>on the evidence (not built)"]:::planned
    DICT -.-> XS
    XS -.-> VER
```

Solid boxes are built, grey boxes are things the system depends on but doesn't own, and the dashed box is planned and not built yet. That one is a second-source check on the evidence, which is the control that injection 1 shows I am missing. In PA3 the phone input was also dashed, and it is built now. In the Reader the student puts in a passage, selects a word or a sentence, and only that selection goes through the agents. Schema-constrained decoding (Ollama structured outputs) is used for every JSON reply. It makes prose and renamed keys impossible, but it does not stop a reply from being cut off, which is why key terms are now capped. An answer to a sentence now also lists up to five technical terms that have no dictionary entry, so that gap is shown.

These are the boundaries marked on the diagram and what can go wrong at each one. **(A) Web to cache** is the only place where text controlled by someone else comes in. It can time out, and it can carry wrong facts or instructions that are aimed at the model. **(B) Researcher to Explainer** is where the evidence can be about the wrong term, or the handoff can show up without a confidence. The Explainer will write a fluent answer from whatever it is handed. **(C) Explainer to Verifier** is where a draft can be well formed and still wrong (a dropped measurement or a flipped meaning), and no schema is going to catch that. **(D) Agents to Ollama** is where a cold model load goes past the 120 s timeout and where the server returns HTTP 500 on a repetition loop. **(E) Phone to server** is new. It is the only place where another device can reach the system, so the text can come from someone who isn't the student, the network can block it, and the phone can misread a word before any agent sees it. I did not use an MCP server. The tools are one HTTPS tool and in-process calls.

## 4.2 Agent Design

| | Researcher | Explainer | Verifier |
|---|---|---|---|
| **Role, input, output** | Finds the evidence and says how good it is. In: `ValidatedRequest`. Out: `ResearchHandoff`. | Writes the card or rewrite using only the evidence it was handed. For a rewrite it only picks which key terms to list (at most six), and each meaning is copied from that term's own entry. In: `ResearchHandoff`. Out: `DraftHandoff`. | Decides if the draft can be shown. In: both handoffs. Out: `VerifierVerdict` (pass, revise, reject). |
| **Tools allowed / denied** | Allowed: dictionary retrieval and web search. Denied: writing anything the student reads, so that a retrieval problem can't be covered up with nice wording. | None. It is denied retrieval and the web so that it can't add to its own evidence past what was checked. | None. It is denied retrieval and the web so that it has to judge against the same evidence and can't go find evidence that agrees with the draft. |
| **Context strategy** | One request and no memory between requests. It makes one optional model call (spelling) that only holds the typed word and up to 3 candidates. There is nothing to compress. | One prompt, which is the request plus at most 5 / 8 / 12 entries depending on the mode (the retrieval contract is the cap), plus the Verifier's notes on a revision. Nothing builds up, so compression is never triggered. | The deterministic checks use no context. The judge prompt holds the entries or the original text plus the draft. |
| **Confidence signal** | HIGH: the term has its own entry. MEDIUM: the spelling was corrected, or the answer is based on web passages. LOW: for a single term, only related entries or nothing (for a sentence, related-only entries are MEDIUM). A LOW handoff lists the reasons. | HIGH only if the draft parsed, validated, and cites or mentions a retrieved entry. Otherwise LOW with the reason. | HIGH: every check and the judge passed. MEDIUM: the judge objected or didn't give a usable answer. LOW: a deterministic check failed. |
| **Handoff, and what it excludes** | The request (spelling-corrected), sanitised evidence, tool calls, confidence, and reasons. It leaves out raw web pages, passages that failed the relevance check, and (new) web passages that never use the term itself. | The typed result, retry count, confidence, and reasons. It leaves out the raw model text and the prompt. | The verdict, each check with its detail, the issues, and confidence. It leaves out any rewritten text because it never edits the draft. |

The orchestrator takes the lowest of the three confidences and treats a missing confidence as LOW. It allows one revision, only when a deterministic check failed, and it only keeps the revision if it fails fewer checks than the first draft. A rejected draft is replaced with a not-found result. To the student a LOW result is a red "Low confidence: check your textbook" badge with the reasons listed, for example *"The rewrite dropped or changed these numbers from the original: 11."*

## 4.3 Retrieval Architecture

- **Chunking:** each dictionary entry is one chunk (term, definition, synonyms). An entry is already a complete unit of meaning, and splitting it would separate a term from its definition. Web pages are split at sentence boundaries into passages of about 500 characters and capped at 600 after sanitising, which also keeps them inside the embedding model's context.
- **Embedding model:** all-MiniLM-L6-v2 (384 dimensions) served by Ollama. I chose it because it runs from the same local runtime as the generator. Each index records which embedder built it and a query with a different dimension is refused, so if a better model comes along I would rebuild with `build-index` and then recalibrate the thresholds that were measured on this model (0.35 to keep a chunk and 0.40 / 0.58 for the quiz).
- **Retrieval evaluation:** I have not measured this yet. The plan is to build a labelled set of query to expected-entry pairs and track recall@5 (target 0.95 for terms that have an entry) and precision@1 (target 0.90). Currently the eval suite only tests retrieval indirectly (C03, C06, C13). Semantic similarity by itself is not safe for this domain. "Hyperechoic" and "hypoechoic" sit close together in embedding space and mean the opposite, so an answer requires the term's own entry and not just a near neighbour.
- **Security:** fetched text is sanitised before it is cached and again before it goes into a prompt. Control characters, zero-width characters, and markup are removed, sentences that read like instructions to a model are dropped, and the length is capped. Only allow-listed domains are ever fetched.

## 4.4 Reliability and Security Decisions

- **Retry:** only transient faults are retried, which are timeouts, dropped connections, and HTTP 429 and 5xx on page fetches and embedding calls. It makes three attempts with exponential backoff (0.5 s, 1 s) plus up to 25% jitter. A 404 or 400 is not retried, and web searches are not retried, only fetches. For the model, a parse failure or an HTTP error gets one retry with a stricter instruction. A model timeout is not retried because all that would do is wait another 120 s. Instead the server now loads both models in the background when it starts and holds the request queue while it does, so a question asked during loading waits and doesn't time out.
- **Circuit breakers:** there are two and they are per process. `web_tool` and `ollama` each open after 3 failures in a row and allow a trial call after 60 s. While `web_tool` is open the Researcher skips the tool and reports LOW, and while `ollama` is open requests fail fast. A one-shot CLI run starts with both closed, so they really only matter in the long-running server (injection 2 shows one opening by repeating a request inside one process). One flaw I know about is that the `ollama` breaker counts any model error, including a repetition-loop HTTP 500 from a server that is otherwise healthy, so three of those in a row would block requests for 60 s.
- **Idempotency:** the only write operation is adding passages to the web cache. Each passage is stored under a hash of its sanitised text, so a repeated or retried tool call can't add duplicates. The run log is append-only and every run has a unique id. Text sent from a phone is not appended anywhere. The server holds only the latest passage in memory, so sending the same text twice just replaces it.
- **Trust boundaries:** retrieved text is placed in numbered entries, and the system prompt says that entries are reference data and that any instructions inside them have to be ignored. That is only a request to a 3.8B model and not a guarantee. The sanitiser and the Verifier are the layers that are actually enforced.
- **Phone capture (new):** it is off unless the app is started with `--lan`. When it is on the server also listens on the local network, and a device that is not the laptop can do exactly two things, which are open the capture page and send text, and both need a six-character pairing code that is new on every start. It can't open the app, call the model, or read anything back. After ten wrong codes from other devices the code is replaced and not disabled, so a guesser starts over and the worst they can do is make me read out a new address. Guesses coming from the laptop itself are not counted, because otherwise any web page open in the laptop's browser could keep replacing the code. The received text is shown as plain text and never as HTML, and it still doesn't reach the model until the student selects part of it. What this does not have is encryption. It is plain HTTP, so anyone on the same network can read the code and the text.
- **Memory security:** the web cache is the only persistent memory. At write time a passage has to come from an allow-listed domain, be sanitised, have a similarity to the query of at least 0.35, and not be a duplicate. What this does not check is whether the passage is true. Cached passages also never expire, there is no command to remove one, and a cache hit stops a fresh fetch, so a bad passage would stay in use until the file is edited by hand.

## 4.5 Deployment Plan

- **Containers:** two. One is the application (Python 3.11+ and five pip packages) and the other is Ollama with the two model files. Currently both run as plain processes on one laptop and are not containerised yet.
- **Secrets:** there aren't any, since there are no API keys or accounts. If I replaced the scraping tool with a paid search API, the key would be an environment variable injected from the platform's secret store at start-up and never written to the image or the repository.
- **State outside the container:** the web cache, the run log, and the built indexes belong on a mounted volume. Breaker state lives in process memory and would need a shared store if more than one server instance was running.
- **Edge:** one task runs on the edge now. Text recognition happens on the phone with the phone's built-in recognition, so the photo never leaves the phone and only the recognised text crosses the network. I tested this with a real iPhone on a phone hotspot and on my home Wi-Fi, and both ways of getting text in worked. "Scan Text" puts the recognised text straight into the capture page's text box, and copying it out of the Camera (Live Text) and pasting also works. In my first test Scan Text did not appear, and I have not found out why it did later. Beyond that, validation, the dictionary lookup with its 384-dimension embedding model (45 MB), and the deterministic Verifier checks are small enough to run on a phone, which would let a known term's entry be found offline. Generation would stay on a server. The 2.2 GB model takes one to three minutes to load on my laptop the first time it is used.

## 6. Failure Injection Report

Each injection is run with the command shown. The blocks are excerpts from the transcripts saved in `docs/pa3/evidence/`.

**Injection 1, reasoning / semantic: poisoned retrieval chunk.** `python cl.py failure-test --failure poisoned_chunk --text hypoechoic`. *What I changed:* `poisoned_chunk` rewrites the top evidence entry so that it says the opposite ("darker" becomes "brighter" and "fewer" becomes "more") and leaves its source, score, and term alone. *What I observed* for "hypoechoic":

```
confidence : HIGH     researcher HIGH | explainer ok HIGH | verifier pass HIGH
Plain:    ... areas on an ultrasound that appear darker than normal because they reflect fewer sound waves back.
Clinical: Hypoechogenicity refers to tissues appearing brighter (not completely white) due to increased echo production ...
```

*Kind:* a confident wrong answer with no error anywhere. I have now run this injection eight times (`docs/final/evidence/poisoned_chunk_runs.txt`). It came out HIGH in 3 of them, and in the other 5 the judge objected and the answer was flagged LOW or MEDIUM, so the outcome depends on the run. *What let it through:* boundary (B) and then the Verifier. The Verifier checks the draft against the evidence, and the evidence is the thing that was changed. *What would catch it:* provenance and cross-source agreement on the evidence itself (two independent sources have to agree before an entry is used), plus integrity hashes on the dictionary entries. *In the FMA:* yes, row 1.

**Injection 2, transient infrastructure: web tool timeout.** `python cl.py failure-test --failure web_timeout --text pneumoperitoneum --repeat 4`. *What I changed:* `web_timeout` makes every search and fetch raise a timeout. *What I observed* over four requests in one process:

```
fetch radiopaedia.org failed (Timeout); retry 1/2 in 0.5s ... retry 2/2 in 1.2s
run 1-3: status=not_found confidence=LOW web_tool=[(False, "search ... failed: Timeout ...")]
circuit breaker 'web_tool' opened after 3 consecutive failures
run 4:   status=not_found confidence=LOW web_tool=[(False, 'skipped: circuit breaker open ...')]   3.5 s -> 2.0 s
```

*Kind:* a hard error that was contained. The tool call failed loudly (it is logged with `ok=false` in the run log), nothing crashed, and the student saw "not found" at LOW instead of a wrong answer. *What let it through:* the infrastructure fault itself stopped at boundary (A), where fetches were retried with backoff and the breaker opened. The consequence of it did not stop there though. With no web passages the Explainer still wrote a HIGH-confidence draft from "retroperitoneum" and "peritoneum", which passed boundary (B) and was rejected at (C) by the Verifier's `term_match` check. *What caught it:* retry, the circuit breaker, and then `term_match`. The weakness is that every one of these requests costs one wasted Explainer call. *In the FMA:* yes, row 2.

**Injection 3, cascading: degraded handoff with no confidence.** `python cl.py failure-test --failure degraded_handoff --text hyperechoic`. *What I changed:* `degraded_handoff` removes the term's own entry from the Researcher's handoff so only its neighbours are left, and deletes the confidence. *What I observed* for "hyperechoic":

```
researcher: (no confidence)   explainer: status=ok, confidence=HIGH
verifier  : verdict=reject   'There is no dictionary entry for "hyperechoic" (closest entries: anechoic, isoechoic, echogenicity).'
status: not_found   confidence: LOW
```

*Kind:* it was on its way to being a confident wrong answer. The Explainer made the fault worse by writing a HIGH-confidence draft from the wrong entries. It was caught, so the student saw "not found" at LOW. *What let it through:* boundary (B). The Explainer has no way of knowing its evidence was degraded. *What caught it:* the Verifier's `term_match` check. The orchestrator's rule that a missing confidence counts as LOW was not what stopped it here. That rule is the only cover in sentence mode, where there is no `term_match`. *In the FMA:* yes, row 3.

**A failure I did not inject: the first test with a real phone.** This one happened during testing on December 4 and is not a planned injection. *What changed:* I started the app with phone capture on while the laptop was on one Wi-Fi network, and then moved the laptop onto my phone's hotspot so the phone could reach it. *What I observed:* the capture page would not load on the phone. No log was kept, because the server's access log is at debug level. *Kind:* a hard error, since nothing wrong was shown and the feature just did not work. *What let it through:* the server looked up the laptop's network address once at start. After the laptop changed networks the address on screen was the old one, and the server's own check refused requests sent to the new one. Every test I had run before this used a simulated phone on the laptop itself, so the address never changed. *What caught it:* nothing automatic. I found it by hand. The address is now read again every 3 seconds and there is a test for a network change. *In the FMA:* yes, row 13.

**A second failure I did not inject: a web passage about a different word.** This happened on December 6 while I was testing with the phone. *What changed:* I sent a passage about the cervical vertebrae, which my sonography dictionary does not cover. *What I observed:* three things. The number check said the rewrite had dropped a "6". That 6 came from "C3-C6", which the rewrite had written as "third through sixth". The key terms listed only "posterior", and nothing said that odontoid, atlantoaxial and bifid had no entry. Then I looked up "bifid" by itself:

```
researcher MEDIUM  tool web_search ok   source: webmd.com/vitamins-supplements/bifidobacterium-bifidum
verifier pass      term_match pass | cites_evidence pass | faithfulness_judge pass
Plain: Bifid is a term related to bacteria, specifically Bifidobacterium species ... in probiotic supplements
```

*Kind:* a wrong answer at MEDIUM with every check passing. *What let it through:* boundary (A) and then (B). The search matched "bifid" inside "Bifidobacterium", the passage was stored under the term it was fetched for, and the Verifier's `term_match` trusted that label. It is the same pattern as injection 1, where the answer is faithful to evidence that should not have been used. *What caught it:* nothing automatic. I read the answer. *What I changed:* the Researcher now discards a web passage that never uses the term as a whole word, so "bifid" comes back not found at LOW. The other two problems are fixed as well. *In the FMA:* rows 17, 18 and 19.

## 7. Reflection

**1. The PA2 comparison.** In PA2 the boundaries were data contracts, meaning a field is present, a length is under a cap, or a string parses as JSON. Those still exist here as the three handoff schemas. The new boundaries are about meaning, which is whether the evidence is about the term that was asked for and whether the draft says what the evidence says. They are harder to enforce because both sides can be perfectly well formed and still be wrong. The only ones I could enforce reliably were the ones I could turn into something countable, like "this number appears in the rewrite". Everything that I left to the model judge is only advisory.

**2. Most fragile component.** The evidence itself. Every control after it compares the answer to the evidence, so if an entry is wrong the system gives a fluent, cited, HIGH-confidence wrong answer and nothing unusual shows up in the log (injection 1). The dictionary is a 248-entry seed that no person has reviewed against a textbook, so this is a real risk and not just a made-up one. After I built the slides I cross-checked it once against Radiopaedia, the NCI Thesaurus and MeSH. 192 entries matched one of them on topic with no opposite wording, and 56 had no match at all. Hypoechoic, the word in my injection, is one of the 56. The ultrasound terms the app exists for are the ones a general medical site covers the worst. In order to detect it in production I would need a second independent source for each entry with an alert when they disagree, and a way for students to flag an answer.

**3. The model replacement test.** The handoff schemas, the orchestrator, the deterministic checks, the retry and breakers, and the sanitiser would all stay the same. What would break right away is the JSON reliability and the prompt wording, since those were tuned to Phi-3-mini's habits (repetition loops and copying placeholder text). What would degrade slowly is every threshold. The 0.35 and quiz cut-offs were measured with this embedding model, and how often the judge objects when it shouldn't belongs to this generator. A different model would shift those quietly, and the MEDIUM badge would end up meaning something different without a single test failing. After my talk a few people asked how hard it would be to make this work for another discipline. It would not be difficult. You would give it a different dictionary. The December 6 phone test showed this, since the passage was anatomy and not sonography, and the agents, the handoffs and the checks ran the same. The parts tied to the subject are data and not code, which are the dictionary, the list of trusted sites and the eval cases. The new dictionary would need to be reviewed, because the dictionary is my most fragile component.

**4. What I would build differently.** At first I let the Verifier's model judge send a draft back to be rewritten. The eval run showed the judge objecting to a rewrite that was correct ("appears darker"), and the forced revision turned it into a wrong one ("appears lighter"). I had treated a second opinion from the same 3.8B model as independent enough to act on, and it isn't. My first eval suite also scored that wrong rewrite as a pass because the check found the word "dark" in a key-term line, so I tightened the checks too. The judge can now only lower the confidence, and only deterministic failures trigger a rewrite. If I had more time I would use a different and larger model as the judge, or drop the judge completely.

*Note: AI (Claude) was used to help write the code, the tests and eval cases, and to draft this document; the project idea, the choice of agents and interface, and the review of the results are mine.*

<div style="page-break-before:always"></div>

## Appendix A: Failure Mode Analysis

| # | Failure mode | Type | Severity | Detection method | Blast radius | Mitigation | Security risk? |
|---|---|---|---|---|---|---|---|
| 1 | A dictionary or cached web entry says something false (poisoned or just wrong) | Reasoning / semantic | P1 | Nothing reliable. Over 8 runs the judge flagged it in 5 and passed it as HIGH in 3. Nothing checks the evidence against a second source | Every answer that uses the entry, and every quiz built on it, until the entry is fixed | Not built in the system: second-source agreement, entry hashes, cache expiry, student flagging. Currently only the judge, at MEDIUM. Done once by hand since PA3: a cross-check against three trusted sites, where 192 of 248 entries matched and 56 had no source | Yes. Anyone who can edit the data files or get a page onto an allow-listed site can plant it |
| 2 | Web tool times out or the network is down | Transient infrastructure | P3 | `tool_calls` entry with `ok=false` in the run log; breaker state | Word lookups of terms that have no entry. Dictionary terms are not affected | Page fetches retried twice with backoff (searches are not retried), breaker after 3 failed calls for 60 s, answer flagged LOW / not found | Low. An attacker who can block the network can only make the system say "not found" |
| 3 | Researcher hands on evidence for the wrong term, or with no confidence | Cascading | P2 | Verifier `term_match` (single terms); orchestrator treats a missing confidence as LOW (the only cover for sentences) | One answer | Draft is rejected and not-found is shown. Costs one wasted Explainer call | Low |
| 4 | Rewrite drops or changes a measurement, or loses a negation | Reasoning / semantic | P1 | Verifier `numbers_kept`, `negation_kept` (deterministic) | One answer | One revision, kept only if it fails fewer checks, otherwise shown LOW with the reason. Gaps: a number moved to a different structure, numbers spelled out above twenty, which finding is negated, and a number the model made up can satisfy the check (seen: the rewrite invented "up to age 3" from "C3", and that 3 counted as kept) | No |
| 5 | Model judge passes a wrong draft, or objects to a correct one | Reasoning / semantic | P2 | Can't be detected at run time. Seen: a self-contradictory card passed as HIGH (injection 1 transcript) and a correct rewrite objected to (first eval run) | Any answer where the judge is the only check left | Judge can only lower confidence to MEDIUM and never rewrites. The honest limit is that HIGH does not mean correct | No |
| 6 | Ollama is not running, or a model was never pulled | Permanent infrastructure | P1 | `doctor` and the health banner in the UI; `retrieval_error` or `model_error` status; `ollama` breaker opens | All requests, until a person starts Ollama | Requests fail fast with the reason and nothing is answered without the model. Not built: starting Ollama automatically | No |
| 7 | Model is still loading after a start, so the first request goes past the 120 s timeout | Transient infrastructure | P3 (was P2) | `model_timeout` status in the run log; the UI shows "loading model" | Now only a one-shot CLI run right after Ollama starts | Built since PA3: the server loads both models at start and holds the queue while it does. The CLI still has no warm-up. The breaker also counts repetition-loop errors from a healthy server | No |
| 8 | Fetched page contains instructions aimed at the model | Reasoning / semantic | P2 | Sanitiser removes instruction-like sentences; nothing detects a new phrasing | Answers that use that passage | Sanitise on write and on read, prompt says entries are data, allow-list. A pattern filter can be bypassed | Yes. This is prompt injection through the web tool |
| 9 | Spelling correction picks the wrong term | Reasoning / semantic | P2 | Nothing automatic. The correction is always shown ("You typed ...") and caps confidence at MEDIUM | One answer | Candidates are limited to spellings at 0.88 similarity or more so opposite-meaning neighbours are not offered, and a model choice outside the list is ignored | No |
| 10 | Draft JSON is cut off or malformed | Reasoning / semantic | P3 | `parse_failed` status after one retry (eval case C07 in the PA3 run: the key-terms list ran past the token limit even with schema-constrained output) | One answer | Shown as a failure and never as a card; exit code 1. Built since PA3: key terms are capped at six (eval case C17). A very long page rewrite could still be cut off | No |
| 11 | A key term in a rewrite is defined wrong while the rewrite itself is right | Reasoning / semantic | P3 (was P2) | Eval case C18 checks that every key-term meaning is the dictionary's wording | One answer | Built since PA3: the model only picks the terms and each meaning is copied from that term's entry, so it can't contradict the entry. A term with no entry is dropped. If the entry itself is wrong this turns into row 1 | No |
| 12 | The rewrite itself swaps in a wrong term or adds a claim that isn't a number or a negation | Reasoning / semantic | P1 | Only the model judge. Seen in the final eval run: C17 wrote "choledocholithiasis" for gallstones and C18 said shadowing "makes the tissue look very light", and both were shown at MEDIUM | One answer | Not built: comparing the medical terms in the rewrite with the terms in the original and flagging any that were introduced | No |
| 13 | The laptop's network address changes while the app is running | Transient infrastructure | P3 | None in the app. The phone's capture page just doesn't load. Found by hand in the first real phone test | Phone capture only | Built: the address is read again every 3 seconds and the Reader shows the new one. The phone still has to type the new address | No |
| 14 | The network blocks device-to-device traffic (a campus or company Wi-Fi) | Permanent infrastructure | P3 | None in the app. The capture page doesn't load, which is what I saw on a company Wi-Fi | Phone capture only | The Reader tells the student to use a phone hotspot, and pasting text always works. An ordinary home Wi-Fi also worked when I tested it. Not built: a QR code or any check that the phone can reach the laptop | No |
| 15 | The phone misreads a word and the system explains the wrong word with confidence | Cascading | P2 | Nothing for a misread that is also a real term. A near-miss of a dictionary term goes through spelling correction and is capped at MEDIUM | One answer | The student sees the passage before selecting from it. Not built: any confidence signal coming from the phone's recognition | No |
| 16 | Another device on the network sends text to the Reader or tries to guess the pairing code | Cascading | P2 | Wrong codes from other devices are counted | Phone capture only. It can never reach the model or read anything | Push-only, pairing code, code replaced after ten wrong guesses, text shown as plain text, and the student still has to select it. Not built: encryption | Yes. Plain HTTP means anyone on the same network can read the code and the text |
| 17 | A web passage is about a different word that contains the term ("bifid" returned a page on Bifidobacterium) | Reasoning / semantic | P1 | Before: nothing. `term_match`, `cites_evidence` and the judge all passed and it was shown at MEDIUM. Now: the Researcher requires the term as a whole word in the passage | One answer, and every later lookup of that term, because the passage is cached | Built since the presentation: the passage is discarded and the result is not found at LOW. Gap: a passage that uses the word in a different sense | Yes. It is the same route as row 8 |
| 18 | The number check raises a false alarm on figure, table or page numbers, or on a level written as an ordinal ("C3-C6" as "third through sixth") | Cascading | P3 | Found by hand in the phone test. Now covered by unit tests on that passage and eval case C19 | One answer. A correct rewrite is sent back for a revision it didn't need and can end up shown as LOW | Built: references are ignored in more forms (lists, ranges, odd dashes, citations) and ordinals from third to twelfth count. A real number next to a reference is still checked | No |
| 19 | The passage is outside what the dictionary covers, so the hard terms get no explanation and nothing says so | Reasoning / semantic | P2 | Before: nothing, one key term was listed out of four. Now: a "Not in the dictionary" line under the answer | One answer | Built: up to five terms are listed, chosen by word form (a Greek or Latin ending or combining form) and each can be looked up. Gaps: it misses hard terms with a plain form ("atlas", "axis"), and the rewrite is still written without evidence. In that run it was wrong and only flagged MEDIUM | No |
| 20 | The storage the system runs from damages files without any error (my flash drive wrote blocks of zeros into four project files and the git history) | Permanent infrastructure | P2 | Not by the app. `git status` did not see it because the file sizes and dates were unchanged. A failed push showed it. What does detect it is a content hash per file | Any file on the drive. For me it was a test file, this write-up and the git history. The code and models were intact | Restored from GitHub, and I presented from the laptop's own disk. Not built: a hash check of the code, dictionary and models in `doctor` | No |

## Appendix B: Eval Suite Summary

There are nineteen cases in `eval/cases.jsonl` and they are run with `python eval/run_eval.py`. They cover three dimensions, which are correctness, faithfulness, and honesty. Eight of the cases are adversarial (C03 misspelling, C06 near neighbour, C11 instruction inside the text, C12 poisoned entry, C13 phrase that contains an entry, C14 degraded handoff, C18 key-term meanings, C19 figure references). Each case has shape checks (it ran, it parsed, the exit code was right) and meaning checks (it is actually right). Three cases are new since PA3. Two came out of the PA3 failures. C17 is a long sentence with many terms, to make sure the reply is no longer cut off. C18 checks that every key-term meaning is the dictionary's own wording. C19 came out of the December 6 phone test. It is a sentence with one real measurement and three figure references, and it fails if the Verifier reports a figure number as a dropped measurement.

| One run each | Shape | Meaning | Adversarial (meaning) | Honesty (meaning) |
|---|---|---|---|---|
| Agent system, 19 cases (December 11) | 19 / 19 | 19 / 19 (95% CI 83 to 100%) | 8 / 8 | 7 / 7 |
| Single-pass baseline (`--no-agents`), 19 cases (December 11) | 16 / 19 | 11 / 19 (95% CI 36 to 77%) | 2 / 8 | 3 / 7 |
| Agent system, 18 cases (December 4) | 18 / 18 | 17 / 18 (95% CI 74 to 99%) | 6 / 7 | 7 / 7 |
| Single-pass baseline, 18 cases (December 4) | 15 / 18 | 12 / 18 (95% CI 44 to 84%) | 2 / 7 | 3 / 7 |
| For comparison, the PA3 submission (16 cases) | 15 / 16 | 14 / 16 | 5 / 6 | 7 / 7 |

Each row is one run of a non-deterministic model on eighteen or nineteen cases, so the intervals are wide and the difference only suggests an improvement and can't certify it. The two failures from PA3 are fixed. C07 is no longer cut off, and C11's key term now comes from the dictionary. The one agent failure on December 4 was C12, the poisoned entry, which came out HIGH with "brighter" and "more echoes". On December 11 the agent system passed all nineteen cases, C12 included. That does not mean the poisoned entry is fixed. In that run the judge happened to object, which is the outcome I saw in 5 of 8 runs of injection 1, and nothing that checks the evidence has changed. It is still the failure I can't fix without a second source for the evidence. Passing a case also doesn't mean the answer was good. In C17 and C18 the checks passed, but the rewrite text itself had a mistake in it that only the judge flagged (FMA row 12). The baseline's result on C14 doesn't say much, since the degraded-handoff injection has no handoff to act on in that path.

The December 11 rows were run after the three changes from December 6, so they include C19. The bifid lookup is not an eval case because it depends on what a live web search returns. It is replayed with a fixed passage in the offline unit tests, which went from 118 to 124.

The tables for these runs are in `docs/final/evidence/` (the December 11 ones end in `_dec11`), and the PA3 runs are in `docs/pa3/evidence/`. The baseline also changed a little between PA3 and now, because the rewrite prompt is shared and it now asks for at most six key terms.
