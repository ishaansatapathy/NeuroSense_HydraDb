"""
One answer model for every arm, with a disk cache (a rerun costs nothing and gives the same text) and an account of
tokens, dollars and seconds per call, which become the cost and latency columns.
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
import threading
import time
from dataclasses import dataclass

from . import config

_lock = threading.Lock()
_db: sqlite3.Connection | None = None


def _cache() -> sqlite3.Connection:
    global _db
    if _db is None:
        config.CACHE.mkdir(parents=True, exist_ok=True)
        # several answer runs may share this file: wait for the lock instead of failing the whole run
        _db = sqlite3.connect(config.CACHE / "llm.sqlite", check_same_thread=False, timeout=120)
        _db.execute("CREATE TABLE IF NOT EXISTS calls (key TEXT PRIMARY KEY, value TEXT)")
    return _db


@dataclass
class Reply:
    text: str
    tokens_in: int
    tokens_out: int
    cost_usd: float
    latency_s: float     # the original call's latency, also when served from the cache
    cached: bool


def chat(system: str, user: str, model: str = config.LLM_MODEL, max_tokens: int = 600) -> Reply:
    key = hashlib.sha256(json.dumps([model, system, user, max_tokens, config.SEED]).encode()).hexdigest()
    with _lock:
        row = _cache().execute("SELECT value FROM calls WHERE key = ?", (key,)).fetchone()
    if row:
        d = json.loads(row[0])
        return Reply(**{**d, "cached": True})

    from openai import OpenAI

    client = OpenAI(api_key=config.openai_key(), max_retries=8, timeout=120)
    t = time.perf_counter()
    resp = client.chat.completions.create(
        model=model, temperature=0, seed=config.SEED, max_tokens=max_tokens,
        messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
    )
    latency = time.perf_counter() - t
    u = resp.usage
    price = config.PRICES.get(model, {"in": 0.0, "out": 0.0})
    d = {"text": resp.choices[0].message.content or "", "tokens_in": u.prompt_tokens, "tokens_out": u.completion_tokens,
         "cost_usd": (u.prompt_tokens * price["in"] + u.completion_tokens * price["out"]) / 1e6, "latency_s": latency}
    with _lock:
        _cache().execute("INSERT OR REPLACE INTO calls VALUES (?, ?)", (key, json.dumps(d)))
        _cache().commit()
    return Reply(**d, cached=False)
