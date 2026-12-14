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
        if not sep or not key or key.startswith("#"):
            continue
        # API keys: the file wins, so a stale system key never sneaks in. Settings (LLM_MODEL, CONTEXT_TOKENS...):
        # the shell wins, so a one-off run can change them without editing .env.
        if key.endswith("_API_KEY") or key not in os.environ:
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
    # second setting; list prices as reported in Nov-Dec 2026 (not from Google's page): check the billing console.
    # Gemini bills thinking tokens as output, and the API may not count them in completion_tokens.
    "gemini-4-neon": {"in": 3.00, "out": 15.00},
    "gemini-4-hydrogen": {"in": 1.50, "out": 7.50},
    "gemini-4-carbon": {"in": 4.00, "out": 20.00},
}

# ---- HydraDB (docker-compose.yml) ----------------------------------------------------------------------------------
HYDRA_URI = os.environ.get("HYDRA_URI", "bolt://127.0.0.1:17687")
HYDRA_TOKEN_FILE = ROOT / ".hydradb" / "auth-token"


GEMINI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta/openai/"   # Gemini's OpenAI-compatible endpoint


def client_args(model: str) -> dict:
    """OpenAI client arguments for a model: Gemini models go through Google's OpenAI-compatible endpoint, so the same
    code path (and the same prompt and budget) serves both. Used only for the second, stronger-model setting."""
    if model.startswith("gemini"):
        key = os.environ.get("GEMINI_API_KEY", "")
        if not key:
            raise SystemExit("GEMINI_API_KEY is not set: put it in neurograph/.env")
        return {"api_key": key, "base_url": GEMINI_BASE_URL}
    return {"api_key": openai_key()}


def openai_key() -> str:
    key = os.environ.get("OPENAI_API_KEY", "")
    if not key:
        raise SystemExit("OPENAI_API_KEY is not set: put it in neurograph/.env")
    return key
