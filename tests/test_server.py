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
    assert jcall(base, "/api/health") == (200, {"ready": True})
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
