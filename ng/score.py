"""
Scores come from the benchmark's own evaluator, unmodified: GraphRAG-Bench's Evaluation.generation_eval at the pinned
commit, run in its own environment (.venv-eval, its pinned langchain versions), with gpt-4o-mini as judge and
BAAI/bge-large-en-v1.5 embeddings, the defaults in the benchmark's README. Nothing here re-implements a metric.
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from . import config

EVAL_REPO = config.DATA / "GraphRAG-Benchmark"


def fetch_evaluator() -> Path:
    if not (EVAL_REPO / "Evaluation").exists():
        subprocess.run(["git", "clone", "-q", f"https://github.com/{config.BENCH_REPO}.git", str(EVAL_REPO)], check=True)
    head = subprocess.run(["git", "-C", str(EVAL_REPO), "rev-parse", "HEAD"], capture_output=True, text=True).stdout
    if not head.startswith(config.BENCH_COMMIT):  # skip when pinned already, so parallel scorers don't race on the lock
        subprocess.run(["git", "-C", str(EVAL_REPO), "checkout", "-q", config.BENCH_COMMIT], check=True)
    return EVAL_REPO


def eval_python() -> str:
    win = config.ROOT / ".venv-eval" / "Scripts" / "python.exe"
    nix = config.ROOT / ".venv-eval" / "bin" / "python"
    return str(win if win.exists() else nix)


def score(arm: str, limit_per_type: int | None = None, fresh: bool = False) -> Path:
    """Judge one arm's answers. Skipped when the answers have not changed since the last scoring, unless fresh."""
    import hashlib

    data_file = config.RUNS / f"answers_{arm}.json"
    out = config.RUNS / f"scores_{arm}.json"
    stamp = config.RUNS / f"scores_{arm}.sha256"
    if not data_file.exists():
        raise SystemExit(f"{data_file.name} is missing: run `python -m ng answer --arm {arm}` first")
    digest = hashlib.sha256(data_file.read_bytes()).hexdigest()
    if out.exists() and stamp.exists() and stamp.read_text().strip() == digest and not fresh:
        print(f"[score] {arm}: answers unchanged since last scoring, keeping {out.name} (FRESH=1 to rejudge)")
        return out
    fetch_evaluator()
    cmd = [eval_python(), "-m", "Evaluation.generation_eval", "--mode", "API", "--model", config.LLM_MODEL,
           "--embedding_model", "BAAI/bge-large-en-v1.5", "--data_file", str(data_file), "--output_file", str(out), "--detailed_output"]
    if limit_per_type:
        cmd += ["--num_samples", str(limit_per_type)]
    # PYTHONUTF8: the evaluator opens files without an encoding, which on Windows means cp1252 and fails on UTF-8
    env = {**os.environ, "LLM_API_KEY": config.openai_key(), "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1"}
    print("[score]", " ".join(cmd[1:]), flush=True)
    subprocess.run(cmd, cwd=EVAL_REPO, env=env, check=True)
    stamp.write_text(digest)
    return out


def strict(tag: str) -> Path:
    """The same answer_correctness metric through ng/strict_eval.py: nothing zeroed or dropped in silence (issue #61)."""
    data_file = config.RUNS / f"answers_{tag}.json"
    judge = os.environ.get("JUDGE_MODEL", "gpt-4o-mini")   # the benchmark's judge; another judge writes its own file
    out = config.RUNS / (f"strict_{tag}.json" if judge == "gpt-4o-mini"
                         else f"strict_{tag}__judge_{judge.replace('.', '').replace('-', '')}.json")
    fetch_evaluator()
    ca = config.client_args(judge)
    env = {**os.environ, "LLM_API_KEY": ca["api_key"], "JUDGE_MODEL": judge, "JUDGE_BASE_URL": ca.get("base_url", ""),
           "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1", "PYTHONPATH": str(EVAL_REPO)}
    subprocess.run([eval_python(), str(config.ROOT / "ng" / "strict_eval.py"), str(data_file), str(out)],
                   cwd=EVAL_REPO, env=env, check=True)
    return out


if __name__ == "__main__":
    if sys.argv[1] == "--strict":
        for tag in sys.argv[2:]:
            strict(tag)
    else:
        score(sys.argv[1], fresh=os.environ.get("FRESH") == "1")
