# ClinicalLingo

A textbook-term translator for diagnostic medical sonography students. Type a word, a sentence, or a page from a textbook; get a plain-language definition card or rewrite that is grounded in a medical dictionary, with an optional comprehension quiz that adapts to how well you understood it.

ECE 6540 (AI Architecture). Project Assignment 3 turned the Project Assignment 2 pipeline into an agentic system: a Researcher, an Explainer and a Verifier under a plain-code orchestrator (see "How an answer is produced" below and `docs/pa3/`). **Grader quick start:** follow "With a normal Python install instead", then "Project Assignment 3: reproduce the results".

The underlying pipeline from Project Assignment 2:

```
Input -> Validation -> Retrieval (dictionary RAG + allow-listed web tool) -> Model Inference (Phi-3-mini, local)
      -> Postprocessing (JSON -> typed result, grounding check) -> Output  [-> Feedback loop: quiz -> similarity -> adapt]
      with a JSONL run log alongside every stage
```

Everything runs locally. No hosted model APIs are used. See `docs/architecture.md` for the diagram and stage contracts, `docs/PLAN.md` for the build plan, `docs/example_runs.md` for example runs with logs, and `docs/writeup.md` for the assignment write-up.

## Running it

The project is designed to live on a flash drive next to its portable runtimes, so it runs on any 64-bit Windows (or, after a one-time setup, Linux x86-64) machine without installing anything:

```
<drive>\
  ClinicalLingo\        this repo
  win\python\           Python 3.13 embeddable build + requirements   (Windows)
  win\ollama\           Ollama zip release, no installer               (Windows)
  linux\                relocatable CPython + Ollama + wheels + setup.sh (Linux)
  models\               Ollama model store: phi3:mini, all-minilm
  env.cmd / env.sh, start-ollama.cmd / .sh, run.cmd / .sh   launchers (copies of scripts/)
```

### Windows

1. Double-click `start-ollama.cmd` (or run it in a terminal) and leave it open. The first model load from a USB drive takes one to three minutes; after that responses take a few seconds. If the PC has an NVIDIA GPU it is used automatically, otherwise it runs on CPU.
2. In another terminal, from the drive root. In **PowerShell** prefix the launcher with `.\` (PowerShell never runs a script from the current folder by bare name); in the classic Command Prompt plain `run` works:

```powershell
.\run doctor                                  # checks Ollama, models, dictionary, index
.\run explain "echogenic" --mode word
.\run explain "The liver is hypoechoic relative to the renal cortex." --mode sentence
.\run explain "<paragraph>" --mode page
.\run explain "hypoechoic" --mode word --quiz          # comprehension feedback loop (interactive)
.\run explain "pneumobilia" --mode word --web          # force the web tool
.\run retrieve "cholelithiasis" --mode word            # show retrieval only, no model call
.\run failure-test --failure malformed_json            # inject a fault and see which boundary catches it
.\run logs -n 5                                        # last 5 run-log entries
```

`run` is `run.cmd` at the drive root (`.\run` in PowerShell); it calls the portable Python on `ClinicalLingo\cl.py`.

### Chat window

```powershell
.\run ui                 # starts a local server and opens a phone-size chat window (Ctrl+C to stop)
.\run ui --no-open       # server only; open the printed http://127.0.0.1:8765/ address yourself
.\run ui --lan           # also accept scanned text from a phone on the same network (see Reader below)
```

Type a term, a sentence, or a passage; the mode is picked from the length and can be overridden under the text box. Each answer has a "Quiz me" button and a Details section with the run id, stage timings, and what was retrieved. The server listens on `127.0.0.1` only and uses nothing beyond the Python standard library. On Windows the window is Microsoft Edge in app mode; elsewhere the default browser opens. The first answer after starting Ollama can time out while the model loads from the drive; ask again.

### Reader: explain part of a passage

The **Reader** tab holds a passage of textbook text. Tap a word to select it, tap it again to grow the selection to its sentence, or drag across any stretch of text; **Explain** sends only that selection through the agents. A passage can be several pages long because only the selection has to fit the input limits.

Text gets in two ways:

- **Paste** it into the box (on Windows, the Snipping Tool can copy text out of a screenshot).
- **From a phone**, using the phone's own text recognition. Start the app with `.\run ui --lan`, open the Reader, and choose "Get text from phone". It shows an address such as `192.168.1.20:8765/p/abc234`. Open that on a phone on the same Wi-Fi or hotspot, tap the box, choose **Scan Text** (iPhone) or paste text copied from a photo, and tap Send. The passage opens in the Reader on the computer. Recognition happens on the phone; nothing leaves the local network.

What `--lan` changes: the server also listens on the local network. Another device can do one thing only, send text to the Reader, and only with the pairing code in that address. It cannot open the app, call the model, or read anything. The code is new on every start and is replaced after 10 wrong guesses from other devices (the Reader then shows the new address). The first time, Windows asks whether to allow Python through the firewall: allow it on private networks. Many campus and guest networks block device-to-device traffic; a phone hotspot avoids that. Without `--lan` nothing outside the computer can reach the app.

### Linux (one-time setup, then the same commands)

```bash
bash linux/setup.sh          # extracts python + ollama into linux/, installs the bundled wheels offline (needs zstd)
bash start-ollama.sh         # terminal 1
bash run.sh doctor           # terminal 2
bash run.sh explain "echogenic" --mode word
```

### With a normal Python install instead

```bash
pip install -r requirements.txt
ollama pull phi3:mini && ollama pull all-minilm      # any Ollama, default host 127.0.0.1:11434
python cl.py build-index                             # only needed after editing data/*.json
python cl.py doctor                                  # should end with STATUS: READY
python cl.py explain "echogenic" --mode word
python cl.py ui                                      # chat window at http://127.0.0.1:8765/
python -m pytest                                     # offline unit tests, no Ollama needed
```

Needs Python 3.11 or newer and [Ollama](https://ollama.com) running (`ollama serve`, or the desktop app). No API keys or accounts are used. The first request after Ollama starts can time out while the model loads; run it again.

### Final project: reproduce the results

```bash
python cl.py explain "hypochoic" --mode word --json          # misspelling: corrected, MEDIUM, agent trace in the JSON
python cl.py explain "The common bile duct measures 4 mm, which is within normal limits." --mode sentence

# failure injections (docs/final/writeup.md section 6; saved transcripts in docs/pa3/evidence/ and docs/final/evidence/)
python cl.py failure-test --failure poisoned_chunk --text hypoechoic        # reasoning: evidence says the opposite
python cl.py failure-test --failure web_timeout --text pneumoperitoneum --repeat 4   # transient: retry, then breaker opens
python cl.py failure-test --failure degraded_handoff --text hyperechoic     # cascading: wrong evidence, no confidence

# eval suite: 19 cases in eval/cases.jsonl, checks in eval/checks.py
# needs the course's evalkit.py copied into eval/ (it is course material and is not part of this repository)
python eval/run_eval.py                 # the agent system
python eval/run_eval.py --no-agents     # single-pass baseline
```

The model is not deterministic, so individual cases can come out differently from the saved runs. `docs/final/Final-writeup.pdf` is the final architecture document, failure mode analysis, failure injection report and reflection (rebuild it with `python scripts/build_pa3.py --doc final`), and `docs/final/deck/` holds the presentation slides as delivered. The Project Assignment 3 submission is kept unchanged in `docs/pa3/`.

### Rebuilding the drive from scratch

`powershell -ExecutionPolicy Bypass -File scripts\setup_drive.ps1` downloads the runtimes, provisions them in a local staging folder, pulls the models, and copies the result next to the repo in one pass. `python scripts/build_writeup.py` rebuilds `docs/architecture.png` and `docs/writeup.pdf` with headless Edge (needs the `markdown` package).

## How an answer is produced (agents)

Three agents run in a fixed order under a plain-code orchestrator (`clinicallingo/agents/`):

| Agent | Does | May call | Hands on |
|---|---|---|---|
| Researcher | Finds the dictionary entries; decides whether an unknown word is a misspelling; calls the web tool when a term has no entry | dictionary retrieval, web search | evidence + confidence |
| Explainer | Writes the definition card or plain-language rewrite from that evidence only | nothing | typed draft + confidence |
| Verifier | Checks the draft: the term has its own entry, every number is kept, negatives stay negative, then a model "judge" looks for contradictions | nothing | pass / revise (once) / reject |

The answer's confidence is the lowest any agent reported, and it is shown with the answer (HIGH, MEDIUM, LOW) along with whatever the Verifier found. Under an answer to a sentence, technical terms that have no dictionary entry are listed so they can be looked up one at a time. A rejected draft is never shown. `--no-agents` runs the original single-pass pipeline instead, for comparison. Web calls are retried on timeouts and 5xx with backoff, and the web tool and Ollama each sit behind a circuit breaker (3 consecutive failures, 60 s). Text fetched from the web is sanitised before it is cached or put in a prompt.

Known limit: the judge is the same small model that writes the draft, so it misses things; the deterministic checks are the reliable part.

## Options and environment

| Flag / variable | Effect |
|---|---|
| `--mode word|sentence|page` | Input limits 64 / 512 / 4000 characters; word mode accepts up to 3 words |
| `--no-web` / `--web` | Never / always call the web tool (default: only in word mode when the dictionary match is weak) |
| `--quiz`, `--answer A` | Run the feedback loop; `--answer` (repeatable) pre-supplies answers for non-interactive runs |
| `--inject-failure X` | `oversized_input`, `empty_retrieval`, `malformed_json`, `empty_output`, `model_timeout`, `poisoned_chunk`, `web_timeout`, `degraded_handoff` |
| `--json` | Print the full run-log entry instead of text |
| `--no-agents` | Single-pass pipeline without the Researcher / Explainer / Verifier agents |
| `--model TAG` | Use another Ollama model tag (default `phi3:mini`) |
| `OLLAMA_HOST` | Ollama address, default `127.0.0.1:11434` |
| `CLINICALLINGO_GEN_MODEL`, `CLINICALLINGO_EMBED_MODEL` | Model tags (default `phi3:mini`, `all-minilm`) |

## Layout

```
cl.py                      entry point (python cl.py ...)
clinicallingo/
  cli.py                   argparse commands
  pipeline.py              orchestration, stage timing, failure injection, run log
  agents/                  Researcher, Explainer, Verifier and the orchestrator that runs them
  reliability.py           retry with backoff and the two circuit breakers
  sanitize.py              cleans web text before it is cached or put in a prompt
  unknown_terms.py         finds technical terms in a passage that have no dictionary entry
  contracts.py             Pydantic models for every stage boundary
  validation.py            Input -> ValidatedRequest
  retrieval/               embedder (Ollama all-minilm), numpy VectorIndex, hybrid Retriever, index builder
  tools/web_search.py      allow-listed web search tool (direct Radiopaedia probe + DuckDuckGo/Yahoo via ddgs)
  inference/backend.py     OllamaBackend, FakeBackend (tests), FaultyBackend (failure injection)
  prompts.py               prompt templates (word / sentence / page / quiz / deeper)
  postprocess.py           lenient JSON parse -> DefinitionCard | Rewrite, grounding check
  feedback.py              quiz generation, cosine-similarity scoring, adaptive follow-up
  output.py                terminal rendering
  server.py                local HTTP server for the chat window (JSON API + page)
  web/index.html           the chat page: Ask and Reader (self-contained, no external files)
  web/phone.html           the page a phone uses to send scanned text to the Reader
  health.py                readiness check shared by doctor and the server
  runlog.py                stage timers + logs/runs.jsonl
data/
  medical_dictionary.json  248 seed entries (student-curated; stub for a licensed dictionary)
  general_dictionary.json  54 everyday academic words
  index/                   built embeddings (committed; rebuild with build-index)
  web_cache/               passages fetched by the web tool (generated, gitignored)
logs/runs.jsonl            one JSON line per run (generated, gitignored)
examples/run_examples.py   produces docs/example_runs.md
tests/                     offline unit tests (HashEmbedder + FakeBackend)
eval/                      eval suite: cases.jsonl (19 cases), checks.py, run_eval.py
scripts/                   launchers, setup_drive.ps1, build_writeup.py
docs/                      final/ (final write-up, slides, evidence), pa3/ (PA3 as submitted), PLAN.md, architecture.md/.png
```

## Not built yet (dashed in the architecture diagram)

A second-source check on the evidence inside the system (the dictionary was cross-checked against trusted sites once, by hand, and that check is not part of the app), a mobile client, encryption for phone capture, per-user rate limiting and content filtering, illustrations, and a shared response cache. Text capture from a phone is built: the phone recognises the text and sends it to the Reader. The dictionary is a seed set written for this prototype and should not be treated as an authoritative clinical reference.

AI use: this prototype was built with the help of an AI coding assistant for code, data curation, and documentation; the architecture, requirements, and review are the author's.
