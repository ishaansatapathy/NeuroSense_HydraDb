"""
Every setting that decides a result lives here, so one diff shows what changed between two runs. The fairness rule:
all arms share the chunks, the answer model, the answer prompt and the context budget; only retrieval differs.
"""
from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
RUNS = ROOT / "runs"
CACHE = RUNS / "cache"


def _load_env(path: Path = ROOT / ".env") -> None:
    """KEY=VALUE lines; the file wins over the shell so a stale system key never sneaks in."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        key, sep, value = line.strip().partition("=")
        if sep and key and not key.startswith("#"):
            os.environ[key] = value.strip().strip('"').strip("'")


_load_env()

# ---- benchmark: GraphRAG-Bench (Xiang et al., ICLR 2026), medical subset, pinned to one commit --------------------
BENCH_REPO = "GraphRAG-Bench/GraphRAG-Benchmark"
BENCH_COMMIT = "fdbab59"
BENCH_FILES = {
    "corpus": "Datasets/Corpus/medical.json",
    "questions": "Datasets/Questions/medical_questions.json",
}

# ---- shared by every arm --------------------------------------------------------------------------------------------
CHUNK_TOKENS = 512          # SelfGraph's own default, so the graph and the vector index see identical chunks
CHUNK_OVERLAP = 64
CONTEXT_TOKENS = int(os.environ.get("CONTEXT_TOKENS", "2000"))  # what the answer model may read, for every arm
LLM_MODEL = os.environ.get("LLM_MODEL", "gpt-4o-mini")   # the paper's generator, so numbers compare with Table 2
EMBED_MODEL = os.environ.get("EMBED_MODEL_LOCAL", "BAAI/bge-base-en-v1.5")  # local: no API cost, no network per query
SEED = 42

# USD per 1M tokens, for the cost column. Update if OpenAI changes prices; the run records which table it used.
PRICES = {
    "gpt-4o-mini": {"in": 0.15, "out": 0.60},
}

# ---- HydraDB (docker-compose.yml) ----------------------------------------------------------------------------------
HYDRA_URI = os.environ.get("HYDRA_URI", "bolt://127.0.0.1:17687")
HYDRA_TOKEN_FILE = ROOT / ".hydradb" / "auth-token"


def openai_key() -> str:
    key = os.environ.get("OPENAI_API_KEY", "")
    if not key:
        raise SystemExit("OPENAI_API_KEY is not set: put it in neurograph/.env")
    return key
