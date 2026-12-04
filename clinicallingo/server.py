"""Local HTTP server for the chat UI.  `python cl.py ui`

Standard library only. By default it binds to 127.0.0.1, so nothing outside this machine can reach it.
The JSON endpoints are the "server API" box of the architecture diagram; the page in
web/index.html is one client of them.

    GET  /                    the chat page (Ask and Reader)
    GET  /api/health          Ollama / models / index readiness
    GET  /api/progress?req_id current stage of an explain request in flight
    POST /api/explain         {text, mode: auto|word|sentence|page, web: auto|never|always, req_id}
    POST /api/quiz/start      {run_id}                 -> question texts
    POST /api/quiz/answer     {run_id, index, answer}  -> scored round with follow-up
    GET  /api/inbox?after=N   text sent from a phone since item N, and whether phone capture is on
    GET  /p/<code>            the phone capture page          } the only two routes another device
    POST /api/inbox           {code, text} from that page     } may use, and only with `--lan`

One model call runs at a time (a lock), because a single local Ollama serves them all.

Phone capture (`ui --lan`): the server also listens on the local network so a phone can scan
textbook text with its own text recognition and send it to the Reader on this machine. A device that
is not this machine can do exactly one thing: push text, and only with the pairing code shown in the
Reader. It cannot open the app, call the model, or read anything back. The code is new on every start
and is replaced after 10 wrong guesses from other devices.
"""
from __future__ import annotations

import hmac
import json
import logging
import os
import secrets
import socket
import subprocess
import sys
import threading
import time
import webbrowser
from collections import OrderedDict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from .contracts import RunLog
from .runlog import StageTimer, new_run_id, now_iso, write_run
from .validation import infer_mode

log = logging.getLogger("clinicallingo.server")

WEB_DIR = Path(__file__).resolve().parent / "web"
DEFAULT_PORT = 8765
MAX_BODY_BYTES = 64 * 1024
MAX_RUNS_KEPT = 50
MAX_ANSWER_CHARS = 2000
QUIZ_QUESTIONS = 2
MAX_INBOX_CHARS = 20000      # a few textbook pages; only the student's selection ever reaches the model
LAN_ADDRESS_TTL_S = 3.0      # how long a looked-up LAN address is trusted before asking the OS again
WARMUP_TIMEOUT_S = 400.0    # first model load from slow storage has taken up to three minutes
MAX_BAD_CODES = 10         # wrong pairing codes from other devices before the code is replaced
CODE_ALPHABET = "abcdefghjkmnpqrstuvwxyz23456789"  # no 0/o, 1/i/l: it is typed on a phone
LOOPBACK = ("127.0.0.1", "::1")


def new_code() -> str:
    return "".join(secrets.choice(CODE_ALPHABET) for _ in range(6))
_MODES = ("auto", "word", "sentence", "page")
_WEB = ("auto", "never", "always")


class ApiError(Exception):
    def __init__(self, code: int, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


class App:
    """Request logic, independent of HTTP so it can be tested directly."""

    def __init__(self, pipeline=None, pipeline_factory=None, health_fn=None, lan_code: str | None = None):
        self._pipeline = pipeline
        self._factory = pipeline_factory
        self._health_fn = health_fn
        self._model_lock = threading.Lock()
        self._state_lock = threading.Lock()
        self._progress: dict[str, str] = {}
        self._runs: OrderedDict[str, dict] = OrderedDict()
        # phone capture: off unless a pairing code was given (ui --lan)
        self.lan_code = lan_code.lower() if lan_code else None
        self._lan_hosts_fixed: tuple[str, ...] | None = None   # set only by tests
        self._lan_hosts_seen: tuple[float, tuple[str, ...]] = (0.0, ())
        self.lan_port = 0
        self.warm = "off"   # off | warming | ready | failed (see warm_up)
        self._inbox: dict = {"id": 0, "text": None}
        self._bad_codes = 0

    # -- phone capture --------------------------------------------------------------------
    @property
    def lan_hosts(self) -> tuple[str, ...]:
        """This machine's LAN addresses: the valid Host values for another device, and what the Reader shows.
        Looked up again every few seconds, not once at start, because the address changes when the laptop
        moves to another network (for example onto a phone's hotspot) while the app is running. The first
        real phone test failed on exactly that: the address shown was the old network's."""
        if self._lan_hosts_fixed is not None:
            return self._lan_hosts_fixed
        if not self.lan_code:
            return ()
        at, hosts = self._lan_hosts_seen
        if time.monotonic() - at > LAN_ADDRESS_TTL_S:
            hosts = tuple(lan_addresses())
            self._lan_hosts_seen = (time.monotonic(), hosts)
        return hosts

    @lan_hosts.setter
    def lan_hosts(self, hosts) -> None:
        self._lan_hosts_fixed = tuple(hosts)

    @property
    def lan_urls(self) -> list[str]:
        """What to type on the phone."""
        return [f"http://{ip}:{self.lan_port}/p/{self.lan_code}" for ip in self.lan_hosts] if self.lan_code else []

    def code_ok(self, code, count_failure: bool = True) -> bool:
        """After MAX_BAD_CODES wrong guesses the code is replaced, not disabled: a guesser starts again from
        nothing (about 9e8 possibilities), and the worst another device can do is make the student read out a
        new address. count_failure is False for this machine's own requests, so a web page open in its browser
        cannot rotate the code by firing guesses at 127.0.0.1."""
        with self._state_lock:
            if not self.lan_code:
                return False
            ok = hmac.compare_digest(str(code or "").strip().strip("/").lower().encode(), self.lan_code.encode())
            if not ok and count_failure:
                self._bad_codes += 1
                if self._bad_codes >= MAX_BAD_CODES:
                    self.lan_code, self._bad_codes = new_code(), 0
                    log.warning("%d wrong pairing codes: the code was replaced; the Reader shows the new address", MAX_BAD_CODES)
            return ok

    def inbox_put(self, body: dict, count_failure: bool = True) -> dict:
        if not self.lan_code:
            raise ApiError(404, "phone capture is off; start the app with --lan")
        if not self.code_ok(body.get("code"), count_failure):
            raise ApiError(403, "wrong pairing code; use the address the Reader is showing now")
        text = body.get("text")
        if not isinstance(text, str) or not text.strip():
            raise ApiError(400, "there is no text to send")
        text = text.strip()
        if len(text) > MAX_INBOX_CHARS:
            raise ApiError(413, f"that is {len(text)} characters; send at most {MAX_INBOX_CHARS} at a time")
        with self._state_lock:
            self._inbox = {"id": self._inbox["id"] + 1, "text": text}
        return {"ok": True, "chars": len(text)}

    def inbox_get(self, after: int) -> dict:
        with self._state_lock:
            item = self._inbox
        return {"id": item["id"], "text": item["text"] if item["id"] > after else None,
                "lan": {"enabled": bool(self.lan_code), "urls": self.lan_urls}}

    def _pipe(self):
        # called with _model_lock held; indexes load on first use so the page can open before they do
        if self._pipeline is None:
            self._pipeline = self._factory()
        return self._pipeline

    def _set_progress(self, req_id: str, stage: str | None) -> None:
        if not req_id:
            return
        with self._state_lock:
            if stage is None:
                self._progress.pop(req_id, None)
            else:
                self._progress[req_id] = stage

    # -- endpoints -------------------------------------------------------------------------
    def health(self) -> dict:
        if self._health_fn is not None:
            h = dict(self._health_fn())
        else:
            from .health import check
            h = check()
        h["warm"] = self.warm
        return h

    def warm_up(self, load) -> None:
        """Load the models before the first question instead of during it. After a start the generator
        can take longer to load than the request timeout, so the first answer used to time out. This holds
        the model lock while it runs, so a question asked meanwhile waits in the queue rather than failing.
        A failure here is only recorded: the health check already explains what is missing."""
        with self._model_lock:
            self.warm = "warming"
            try:
                load()
                self.warm = "ready"
            except Exception as e:  # noqa: BLE001 - e.g. Ollama not started yet
                log.warning("warm-up failed: %s", e)
                self.warm = "failed"

    def progress(self, req_id: str) -> dict:
        with self._state_lock:
            return {"stage": self._progress.get(req_id)}

    def explain(self, body: dict) -> dict:
        text, mode, web = body.get("text"), body.get("mode", "auto"), body.get("web", "auto")
        req_id = str(body.get("req_id") or "")[:64]
        if not isinstance(text, str):
            raise ApiError(400, "text must be a string")
        if mode not in _MODES:
            raise ApiError(400, f"mode must be one of {_MODES}")
        if web not in _WEB:
            raise ApiError(400, f"web must be one of {_WEB}")
        mode_source = "user"
        if mode == "auto":
            mode, mode_source = infer_mode(text), "auto"

        self._set_progress(req_id, "queued")
        try:
            with self._model_lock:
                result, retrieval, entry = self._pipe().explain(
                    text, mode, force_web=(web == "always"),
                    allow_web={"never": False, "always": True}.get(web),
                    on_stage=lambda s: self._set_progress(req_id, s))
        except Exception as e:  # noqa: BLE001 - e.g. Ollama not running; the page shows the reason
            log.exception("explain failed")
            return {"status": "error", "mode": mode, "mode_source": mode_source,
                    "reason": f"{type(e).__name__}: {e}"}
        finally:
            self._set_progress(req_id, None)

        out = {"run_id": entry.run_id, "mode": mode, "mode_source": mode_source, "status": entry.status,
               "latency_ms": entry.latency_ms, "stages": entry.stages, "can_quiz": False,
               "confidence": entry.confidence, "agents": entry.agents}
        if result is None:  # rejected by Validation
            out["reason"] = (entry.error or "").removeprefix("rejected_input: ")
            return out
        out["result"] = result.model_dump(exclude_none=True)
        out["retrieval"] = {
            "coverage": retrieval.coverage, "used_web": retrieval.used_web,
            "web_cache_hit": retrieval.web_cache_hit, "web_error": retrieval.web_error,
            "chunks": [{"term": c.term, "score": round(c.score, 3), "index_name": c.index_name,
                        "source": c.source} for c in retrieval.chunks],
        }
        out["can_quiz"] = result.status in ("ok", "not_found") and bool(retrieval.chunks)
        with self._state_lock:
            self._runs[entry.run_id] = {"result": result, "retrieval": retrieval, "questions": None,
                                        "can_quiz": out["can_quiz"]}
            while len(self._runs) > MAX_RUNS_KEPT:
                self._runs.popitem(last=False)
        return out

    def _run(self, body: dict) -> dict:
        with self._state_lock:
            run = self._runs.get(str(body.get("run_id") or ""))
        if run is None:
            raise ApiError(404, "unknown run_id (the server may have restarted); ask again first")
        return run

    def quiz_start(self, body: dict) -> dict:
        run = self._run(body)
        if not run["can_quiz"]:
            raise ApiError(409, "this answer has no dictionary entries to build questions from")
        try:
            with self._model_lock:
                pipe = self._pipe()
                run["questions"] = pipe.feedback.make_questions(run["result"], run["retrieval"], QUIZ_QUESTIONS)
                source = run["source"] = pipe.feedback.last_question_source
        except Exception as e:  # noqa: BLE001
            log.exception("quiz start failed")
            raise ApiError(502, f"{type(e).__name__}: {e}")
        return {"questions": [q.question for q in run["questions"]], "source": source}

    def quiz_answer(self, body: dict) -> dict:
        run = self._run(body)
        index, answer = body.get("index"), body.get("answer")
        if not isinstance(index, int) or isinstance(index, bool) or index < 0:
            raise ApiError(400, "index out of range")
        if not isinstance(answer, str):
            raise ApiError(400, "answer must be a string")
        answer = answer[:MAX_ANSWER_CHARS]
        timer = StageTimer()
        try:
            with self._model_lock:  # questions are read under the same lock quiz_start writes them under
                questions, source = run["questions"], run.get("source")
                if not questions:
                    raise ApiError(409, "start the quiz first")
                if index >= len(questions):
                    raise ApiError(400, "index out of range")
                pipe = self._pipe()
                with timer.stage(f"q{index + 1}_score_followup"):
                    rnd = pipe.feedback.run_round(questions[index], answer, run["retrieval"])
        except ApiError:
            raise
        except Exception as e:  # noqa: BLE001
            log.exception("quiz answer failed")
            raise ApiError(502, f"{type(e).__name__}: {e}")
        try:
            write_run(RunLog(run_id=new_run_id(), ts=now_iso(), command="quiz", mode=run["result"].mode,
                             input_chars=len(answer), stages=timer.stages, latency_ms=timer.finish(),
                             model={"backend": pipe.backend.name, "question_source": source},
                             retrieval={"k": len(run["retrieval"].chunks)}, status="ok",
                             output={"explain_run_id": body.get("run_id"), "rounds": [rnd.model_dump()]}),
                      pipe.run_log_path)
        except OSError as e:  # the student still gets the scored round if the log cannot be written
            log.warning("could not write quiz run log: %s", e)
        return rnd.model_dump()


def make_handler(app: App, local_addrs: tuple[str, ...] = LOOPBACK):
    """local_addrs: client addresses treated as "this machine" (tests pass () to act as another device)."""

    class Handler(BaseHTTPRequestHandler):
        server_version = "ClinicalLingo"

        def _is_local(self) -> bool:
            return self.client_address[0] in local_addrs

        def _phone_route(self, method: str, path: str) -> bool:
            return (method == "GET" and path.startswith("/p/")) or (method == "POST" and path == "/api/inbox")

        def _refusal(self, method: str, path: str) -> str | None:
            """Why this request is refused before any routing, or None. Another device may only use the two
            phone-capture routes, addressed to one of this machine's own LAN addresses."""
            host = (self.headers.get("Host") or "").rsplit(":", 1)[0]
            if self._is_local():
                # refuse requests addressed to any other name (DNS-rebinding guard)
                return None if host in ("127.0.0.1", "localhost") else "local requests only"
            if not app.lan_code or host not in app.lan_hosts:
                return "local requests only"
            return None if self._phone_route(method, path) else "this device can only send text to the reader"

        def _phone_page(self, code: str) -> None:
            if not app.code_ok(code, count_failure=not self._is_local()):
                return self._send(403, b"Wrong or expired pairing code. Check the address shown in the Reader.",
                                  "text/plain; charset=utf-8")
            try:
                self._send(200, (WEB_DIR / "phone.html").read_bytes(), "text/html; charset=utf-8")
            except OSError as e:
                self._json(500, {"error": f"page missing: {e}"})

        def log_message(self, fmt, *args):  # route access logs through logging, quietly
            log.debug("%s %s", self.address_string(), fmt % args)

        def _send(self, code: int, body: bytes, ctype: str) -> None:
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            try:
                self.end_headers()
                self.wfile.write(body)
            except ConnectionError:  # the page was closed while the model was still working
                log.debug("client went away before the reply was sent")

        def _drain(self) -> None:
            """Read (and discard) the request body before an error reply; closing with unread data
            makes Windows reset the connection, and the page would see a network error, not the reply."""
            try:
                left = min(int(self.headers.get("Content-Length") or 0), 8 * 1024 * 1024)
            except ValueError:
                return
            while left > 0:
                chunk = self.rfile.read(min(left, 65536))
                if not chunk:
                    break
                left -= len(chunk)

        def _json(self, code: int, obj: dict) -> None:
            self._send(code, json.dumps(obj).encode("utf-8"), "application/json; charset=utf-8")

        def do_GET(self):  # noqa: N802
            url = urlparse(self.path)
            refusal = self._refusal("GET", url.path)
            if refusal:
                return self._json(403, {"error": refusal})
            if url.path.startswith("/p/"):
                return self._phone_page(url.path[3:])
            if url.path == "/api/inbox":
                try:
                    after = int((parse_qs(url.query).get("after") or ["0"])[0])
                except ValueError:
                    after = 0
                return self._json(200, app.inbox_get(after))
            if url.path in ("/", "/index.html"):
                try:
                    return self._send(200, (WEB_DIR / "index.html").read_bytes(), "text/html; charset=utf-8")
                except OSError as e:
                    return self._json(500, {"error": f"page missing: {e}"})
            if url.path == "/api/health":
                return self._json(200, app.health())
            if url.path == "/api/progress":
                return self._json(200, app.progress((parse_qs(url.query).get("req_id") or [""])[0]))
            self._json(404, {"error": "not found"})

        def do_POST(self):  # noqa: N802
            routes = {"/api/explain": app.explain, "/api/quiz/start": app.quiz_start,
                      "/api/quiz/answer": app.quiz_answer, "/api/inbox": app.inbox_put}
            path = urlparse(self.path).path
            fn = routes.get(path)
            refusal = self._refusal("POST", path)
            try:
                length = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                length = -1
            # JSON only: a cross-site page cannot send this content type without a preflight we never answer
            is_json = (self.headers.get("Content-Type") or "").lower().startswith("application/json")
            if refusal or fn is None or not is_json or not 0 <= length <= MAX_BODY_BYTES:
                self._drain()
                if refusal:
                    return self._json(403, {"error": refusal})
                if fn is None:
                    return self._json(404, {"error": "not found"})
                if not is_json:
                    return self._json(415, {"error": "Content-Type must be application/json"})
                return self._json(413, {"error": f"body must be at most {MAX_BODY_BYTES} bytes"})
            try:
                body = json.loads(self.rfile.read(length).decode("utf-8"))
                if not isinstance(body, dict):
                    raise ValueError("expected a JSON object")
            except (ValueError, UnicodeDecodeError) as e:
                return self._json(400, {"error": f"invalid JSON body: {e}"})
            try:
                reply = 200, (app.inbox_put(body, count_failure=not self._is_local()) if path == "/api/inbox" else fn(body))
            except ApiError as e:
                reply = e.code, {"error": e.message}
            except Exception as e:  # noqa: BLE001 - always answer, so the page can show a reason
                log.exception("request failed")
                reply = 500, {"error": f"{type(e).__name__}: {e}"}
            self._json(*reply)

    return Handler


class _Server(ThreadingHTTPServer):
    # On Windows SO_REUSEADDR lets two processes bind the same port; turn it off there so a busy port is detected.
    allow_reuse_address = sys.platform != "win32"


def make_server(app: App, port: int = DEFAULT_PORT, host: str = "127.0.0.1", tries: int = 20,
                local_addrs: tuple[str, ...] = LOOPBACK) -> ThreadingHTTPServer:
    last: OSError | None = None
    for p in ([0] if port == 0 else range(port, port + tries)):
        try:
            return _Server((host, p), make_handler(app, local_addrs))
        except OSError as e:
            last = e
    raise OSError(f"no free port in {port}-{port + tries - 1}: {last}")


def _find_edge() -> str | None:
    for var in ("ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA"):
        base = os.environ.get(var)
        if base:
            exe = Path(base) / "Microsoft" / "Edge" / "Application" / "msedge.exe"
            if exe.exists():
                return str(exe)
    return None


def open_app_window(url: str) -> None:
    """Phone-size app window in Edge when it is there (every Windows PC), else the default browser.
    If Edge is already running it reuses that process and may ignore --window-size; the page keeps
    its phone-width layout either way. A private --user-data-dir would force the size but would
    write a browser profile to the drive, so it is not used."""
    edge = _find_edge() if sys.platform == "win32" else None
    if edge:
        try:
            subprocess.Popen([edge, f"--app={url}", "--window-size=390,844"],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return
        except OSError as e:
            log.warning("could not start Edge (%s); using the default browser", e)
    webbrowser.open(url)


def lan_addresses() -> list[str]:
    """The IPv4 address this machine uses to reach its network (the one a phone on the same Wi-Fi or
    hotspot can reach). Only if that cannot be determined: every non-loopback, non-link-local address
    of the host, which on a PC with virtual adapters or a VPN lists some that will not work."""
    try:  # connecting a UDP socket sends nothing; it only makes the OS pick the outgoing interface
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("10.255.255.255", 1))
            ip = s.getsockname()[0]
        if not ip.startswith(("127.", "169.254.", "0.")):
            return [ip]
    except OSError:
        pass
    try:
        found = [i[4][0] for i in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET)]
    except OSError:
        found = []
    return [ip for ip in dict.fromkeys(found) if not ip.startswith(("127.", "169.254."))]


def serve(port: int = DEFAULT_PORT, model: str | None = None, open_window: bool = True,
          agents: bool = True, lan: bool = False) -> int:
    def factory():
        from .inference.backend import OllamaBackend
        from .pipeline import Pipeline
        return Pipeline(backend=OllamaBackend(model=model) if model else None, agents=agents)

    def health():
        from .health import check
        return check(model)

    app = App(pipeline_factory=factory, health_fn=health, lan_code=new_code() if lan else None)
    httpd = make_server(app, port, host="0.0.0.0" if lan else "127.0.0.1")
    url = f"http://127.0.0.1:{httpd.server_address[1]}/"
    print(f"ClinicalLingo UI: {url}   (Ctrl+C to stop)")
    if lan:
        app.lan_port = httpd.server_address[1]
        if app.lan_urls:
            print("Phone capture is on. On a phone on the same network, open:")
            for u in app.lan_urls:
                print("   " + u)
            print("Other devices can only send text with that code; Windows may ask to allow Python through the firewall.")
        else:
            print("Phone capture is on, but this machine has no network address; connect to Wi-Fi or a hotspot and restart.")
    def load_models():
        from .contracts import Prompt
        from .inference.backend import OllamaBackend
        from .retrieval.embedder import OllamaEmbedder
        OllamaEmbedder().embed(["warm up"])
        backend = OllamaBackend(model=model) if model else OllamaBackend()
        backend.generate(Prompt(system="You are a test.", user="Reply with the word ok.", max_tokens=3,
                                timeout_s=WARMUP_TIMEOUT_S, json_mode=False))

    threading.Thread(target=app.warm_up, args=(load_models,), daemon=True, name="warm-up").start()
    if open_window:
        open_app_window(url)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()
    return 0
