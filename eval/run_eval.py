#!/usr/bin/env python3
"""Run the eval suite with whichever Python started this script.

    python eval/run_eval.py                 # the agent system
    python eval/run_eval.py --no-agents     # the single-pass baseline, for comparison
    python eval/run_eval.py --only C03,C12

Needs Ollama running with phi3:mini and all-minilm (see the README). Results go to eval/runs/<timestamp>/.

evalkit.py (the course's evaluation runner) is expected next to this file. It takes a config whose
command is a shell string, so this wrapper writes a config that names the current interpreter by
absolute path; that keeps the suite independent of drive letter and of what `python` means on PATH.
"""
import argparse
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-agents", action="store_true")
    ap.add_argument("--only", default="")
    a = ap.parse_args()
    kit = os.path.join(HERE, "evalkit.py")
    if not os.path.exists(kit):
        print("eval/evalkit.py is missing: copy the course's evalkit.py into the eval folder.", file=sys.stderr)
        return 3
    cfg = os.path.join(HERE, "eval.local.json")
    with open(cfg, "w", encoding="utf-8") as f:
        json.dump({"command": '"%s" eval_runner.py {input_file}' % sys.executable, "cases": "cases.jsonl",
                   "checks_module": "checks.py", "timeout_s": 300}, f, indent=1)
    env = dict(os.environ, CL_EVAL_EXTRA="--no-agents" if a.no_agents else "")
    cmd = [sys.executable, kit, "run", "--config", cfg] + (["--only", a.only] if a.only else [])
    return subprocess.run(cmd, cwd=HERE, env=env).returncode


if __name__ == "__main__":
    sys.exit(main())
