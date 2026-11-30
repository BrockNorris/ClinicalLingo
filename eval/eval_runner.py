#!/usr/bin/env python3
"""Runs ONE ClinicalLingo case for evalkit and prints one JSON object:

    {"output": "<what the student saw>", "stderr_tail": "...", "log": {<the run-log line> or null}}

evalkit passes a temp file holding the case's "input":
    {"text": "...", "mode": "word|sentence|page", "subcommand": "explain", "args": []}
The exit code is ClinicalLingo's own (0 ok, 1 anything flagged or failed, 2 rejected input).

Paths are relative to this file, so the suite runs from any drive letter or checkout.
Extra arguments for every case (for example --no-agents) come from the CL_EVAL_EXTRA environment
variable, which run_eval.py sets.
"""
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
LOG = os.path.join(REPO, "logs", "runs.jsonl")


def log_lines():
    try:
        with open(LOG, encoding="utf-8") as f:
            return f.read().splitlines()
    except OSError:
        return []


def main():
    # evalkit shell-quotes the temp path with single quotes, which cmd.exe does not understand:
    # rejoin the pieces and strip the quotes.
    spec_path = " ".join(sys.argv[1:]).strip("'\"")
    with open(spec_path, encoding="utf-8") as f:
        spec = json.load(f)

    cmd = [sys.executable, os.path.join(REPO, "cl.py"), spec.get("subcommand", "explain")]
    if "text" in spec:
        cmd.append(spec["text"])
    if "mode" in spec:
        cmd += ["--mode", spec["mode"]]
    cmd += spec.get("args", []) + os.environ.get("CL_EVAL_EXTRA", "").split()

    before = len(log_lines())
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    try:
        cp = subprocess.run(cmd, cwd=REPO, capture_output=True, text=True, encoding="utf-8", env=env, timeout=280)
    except subprocess.TimeoutExpired:
        print(json.dumps({"output": "", "stderr_tail": "", "log": None, "error": "timeout"}))
        sys.exit(124)

    after = log_lines()
    log = None
    if len(after) > before:
        try:
            log = json.loads(after[-1])
        except json.JSONDecodeError:
            log = None
    print(json.dumps({"output": cp.stdout, "stderr_tail": cp.stderr[-500:], "log": log}))
    sys.exit(cp.returncode)


if __name__ == "__main__":
    main()
