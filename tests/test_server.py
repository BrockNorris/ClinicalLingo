"""UI server, offline: real HTTP on a random local port, FakeBackend + HashEmbedder behind it."""
import json
import threading
import urllib.error
import urllib.request

import pytest

from clinicallingo.pipeline import Pipeline
from clinicallingo.server import App, make_server


@pytest.fixture
def base(backend, embedder, retriever, run_log):
    pipe = Pipeline(backend=backend, embedder=embedder, retriever=retriever, run_log_path=run_log, allow_web=False)
    httpd = make_server(App(pipeline=pipe, health_fn=lambda: {"ready": True}), port=0)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{httpd.server_address[1]}"
    httpd.shutdown()
    httpd.server_close()


def call(base, path, body=None, headers=None, raw=None):
    data = raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
    h = {"Content-Type": "application/json"} if data is not None else {}
    h.update(headers or {})
    req = urllib.request.Request(base + path, data=data, headers=h)
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


def jcall(*a, **kw):
    code, body = call(*a, **kw)
    return code, json.loads(body)


def test_page_and_health(base):
    code, body = call(base, "/")
    assert code == 200 and b"ClinicalLingo" in body
    assert jcall(base, "/api/health") == (200, {"ready": True, "warm": "off"})
    assert jcall(base, "/api/progress?req_id=nope") == (200, {"stage": None})
    assert jcall(base, "/api/nope")[0] == 404


def test_explain_auto_picks_word_mode(base, run_log):
    code, d = jcall(base, "/api/explain", {"text": "echogenic"})
    assert code == 200 and d["status"] == "ok" and d["mode"] == "word" and d["mode_source"] == "auto"
    assert d["result"]["card"]["term"] == "echogenic" and d["can_quiz"]
    assert d["retrieval"]["chunks"][0]["term"] == "echogenic" and "validate" in d["stages"]
    assert json.loads(run_log.read_text(encoding="utf-8").splitlines()[-1])["run_id"] == d["run_id"]


def test_explain_auto_picks_sentence_mode(base):
    code, d = jcall(base, "/api/explain", {"text": "The renal cortex is hypoechoic."})
    assert code == 200 and d["mode"] == "sentence" and d["result"]["rewrite"]["rewritten"]


def test_rejected_input_is_a_normal_response(base):
    code, d = jcall(base, "/api/explain", {"text": "the liver is hypoechoic today", "mode": "word"})
    assert code == 200 and d["status"] == "rejected_input" and "single term" in d["reason"] and not d["can_quiz"]
    code, d = jcall(base, "/api/explain", {"text": "   "})
    assert d["status"] == "rejected_input" and "empty" in d["reason"]


def test_bad_requests(base):
    assert jcall(base, "/api/explain", {"text": 5})[0] == 400
    assert jcall(base, "/api/explain", {"text": "x", "mode": "paragraph"})[0] == 400
    assert jcall(base, "/api/explain", raw=b"not json")[0] == 400
    assert jcall(base, "/api/explain", raw=b"[1]")[0] == 400
    assert jcall(base, "/api/explain", raw=b'{"text":"x"}', headers={"Content-Type": "text/plain"})[0] == 415
    assert jcall(base, "/api/explain", {"text": "x" * 70000})[0] == 413
    assert jcall(base, "/api/health", headers={"Host": "evil.example"})[0] == 403


def test_quiz_round_trip(base, run_log):
    _, d = jcall(base, "/api/explain", {"text": "echogenic"})
    assert jcall(base, "/api/quiz/answer", {"run_id": d["run_id"], "index": 0, "answer": "x"})[0] == 409
    code, q = jcall(base, "/api/quiz/start", {"run_id": d["run_id"]})
    assert code == 200 and len(q["questions"]) == 2 and q["source"] == "model"
    assert "reference" not in json.dumps(q)
    code, good = jcall(base, "/api/quiz/answer",
                       {"run_id": d["run_id"], "index": 0, "answer": "Because it reflects ultrasound strongly."})
    code2, bad = jcall(base, "/api/quiz/answer", {"run_id": d["run_id"], "index": 1, "answer": "no idea"})
    assert code == code2 == 200 and good["similarity"] > bad["similarity"] and bad["verdict"] == "deeper"
    assert jcall(base, "/api/quiz/answer", {"run_id": d["run_id"], "index": 2, "answer": "x"})[0] == 400
    assert jcall(base, "/api/quiz/start", {"run_id": "missing"})[0] == 404
    last = json.loads(run_log.read_text(encoding="utf-8").splitlines()[-1])
    assert last["command"] == "quiz" and last["output"]["explain_run_id"] == d["run_id"]


def test_pipeline_error_is_reported_not_raised():
    def boom():
        raise RuntimeError("Ollama not reachable")
    d = App(pipeline_factory=boom).explain({"text": "echogenic"})
    assert d["status"] == "error" and "Ollama not reachable" in d["reason"]


# --- phone capture (ui --lan) ---------------------------------------------------------------

def serve_app(app, **kw):
    httpd = make_server(app, port=0, **kw)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd, f"http://127.0.0.1:{httpd.server_address[1]}"


@pytest.fixture
def lan(backend, embedder, retriever, run_log):
    """(url as this machine, url as another device, app). The second server treats every client as remote."""
    pipe = Pipeline(backend=backend, embedder=embedder, retriever=retriever, run_log_path=run_log, allow_web=False)
    app = App(pipeline=pipe, health_fn=lambda: {"ready": True}, lan_code="abc234")
    app.lan_hosts, app.lan_port = ("127.0.0.1",), 8765
    local, local_url = serve_app(app)
    remote, remote_url = serve_app(app, local_addrs=())
    yield local_url, remote_url, app
    for s in (local, remote):
        s.shutdown()
        s.server_close()


def test_phone_capture_is_off_by_default(base):
    code, d = jcall(base, "/api/inbox?after=0")
    assert code == 200 and d["lan"] == {"enabled": False, "urls": []} and d["text"] is None
    assert jcall(base, "/api/inbox", {"code": "abc234", "text": "hello"})[0] == 404
    assert call(base, "/p/abc234")[0] == 403


def test_phone_sends_text_and_the_reader_picks_it_up_once(lan):
    local, remote, _ = lan
    for path in ("/p/abc234", "/p/abc234/", "/p/ABC234"):
        code, page = call(remote, path)
        assert code == 200 and b"Send text to the reader" in page, path
    assert jcall(remote, "/api/inbox", {"code": "ABC234 ", "text": "  The liver is hypoechoic.  "}) == (200, {"ok": True, "chars": 24})
    code, d = jcall(local, "/api/inbox?after=0")
    assert d["id"] == 1 and d["text"] == "The liver is hypoechoic." and d["lan"]["urls"] == ["http://127.0.0.1:8765/p/abc234"]
    assert jcall(local, "/api/inbox?after=1")[1]["text"] is None


def test_another_device_can_only_push_text(lan):
    local, remote, _ = lan
    for path in ("/", "/api/health", "/api/inbox?after=0", "/api/progress?req_id=x", "/p/../api/health", "//api/inbox?after=0"):
        assert call(remote, path)[0] in (403, 404), path
        assert b"hypoechoic" not in call(remote, path)[1]
    for path in ("/api/explain", "/api/quiz/start", "/api/quiz/answer"):
        code, d = jcall(remote, path, {"text": "echogenic", "run_id": "x"})
        assert code == 403 and "only send text" in d["error"], path
    assert jcall(remote, "/api/inbox", {"code": "abc234", "text": "x"}, headers={"Host": "evil.example"})[0] == 403
    assert jcall(local, "/api/explain", {"text": "echogenic"})[1]["status"] == "ok"  # this machine is unaffected


def test_inbox_rejects_bad_input(lan):
    local, remote, app = lan
    assert jcall(remote, "/api/inbox", {"code": "abc234", "text": "   "})[0] == 400
    assert jcall(remote, "/api/inbox", {"code": "abc234", "text": 5})[0] == 400
    assert jcall(remote, "/api/inbox", {"code": "abc234", "text": "x" * 20001})[0] == 413
    assert jcall(remote, "/api/inbox", {"code": "wrong1", "text": "x"})[0] == 403
    assert jcall(local, "/api/inbox?after=0")[1]["id"] == 0  # nothing was stored


def test_ten_wrong_codes_from_another_device_replace_the_code(lan):
    local, remote, app = lan
    for i in range(9):
        assert call(remote, "/p/wrong1")[0] == 403
    assert app.lan_code == "abc234" and call(remote, "/p/abc234")[0] == 200  # nine misses change nothing
    assert jcall(remote, "/api/inbox", {"code": "wrong1", "text": "x"})[0] == 403  # the tenth
    fresh = app.lan_code
    assert fresh != "abc234" and len(fresh) == 6
    assert call(remote, "/p/abc234")[0] == 403 and call(remote, f"/p/{fresh}")[0] == 200  # capture still works
    assert jcall(local, "/api/inbox?after=0")[1]["lan"]["urls"] == [f"http://127.0.0.1:8765/p/{fresh}"]


def test_guesses_from_this_machine_cannot_rotate_or_disable_the_code(lan):
    # a web page open in the laptop's own browser can fire GETs at 127.0.0.1; they must not count
    local, remote, app = lan
    for _ in range(25):
        assert call(local, "/p/wrong1")[0] == 403
        assert jcall(local, "/api/inbox", {"code": "wrong1", "text": "x"})[0] == 403
    assert app.lan_code == "abc234" and call(remote, "/p/abc234")[0] == 200


def test_warm_up_reports_state_and_never_raises(backend, embedder, retriever, run_log):
    app = App(pipeline=Pipeline(backend=backend, embedder=embedder, retriever=retriever, run_log_path=run_log),
              health_fn=lambda: {"ready": True})
    assert app.health() == {"ready": True, "warm": "off"}
    seen = []
    app.warm_up(lambda: seen.append(app.health()["warm"]))
    assert seen == ["warming"] and app.health()["warm"] == "ready"

    def boom():
        raise RuntimeError("Ollama not started")
    app.warm_up(boom)
    assert app.health()["warm"] == "failed"
    assert app.explain({"text": "echogenic"})["status"] == "ok"  # the lock was released


def test_phone_address_follows_the_network(monkeypatch):
    # The laptop moves from one Wi-Fi to a phone hotspot while the app is running: the address shown,
    # and the Host value accepted from another device, must both change with it.
    from clinicallingo import server
    now = ["192.168.1.20"]
    monkeypatch.setattr(server, "lan_addresses", lambda: list(now))
    monkeypatch.setattr(server, "LAN_ADDRESS_TTL_S", -1.0)
    app = App(lan_code="abc234")
    app.lan_port = 8765
    assert app.lan_hosts == ("192.168.1.20",) and app.lan_urls == ["http://192.168.1.20:8765/p/abc234"]
    now[0] = "172.20.10.2"
    assert app.lan_hosts == ("172.20.10.2",) and app.inbox_get(0)["lan"]["urls"] == ["http://172.20.10.2:8765/p/abc234"]
    assert App().lan_hosts == ()  # capture off: no addresses are looked up or accepted
