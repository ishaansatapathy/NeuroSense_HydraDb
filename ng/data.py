"""
The benchmark is downloaded, never shipped: the corpus is NCCN patient guidelines, whose redistribution rights are
not confirmed, so the repo holds only the commit hash and `make data` fetches the files.
"""
from __future__ import annotations

import ast
import hashlib
import json
import urllib.request
from dataclasses import dataclass

from . import config

RAW = "https://raw.githubusercontent.com/{repo}/{commit}/{path}"


def download(force: bool = False) -> None:
    out = config.DATA / "graphrag-bench"
    out.mkdir(parents=True, exist_ok=True)
    for name, path in config.BENCH_FILES.items():
        target = out / f"medical_{name}.json"
        if target.exists() and not force:
            continue
        url = RAW.format(repo=config.BENCH_REPO, commit=config.BENCH_COMMIT, path=path)
        with urllib.request.urlopen(url, timeout=120) as r:
            target.write_bytes(r.read())
        print(f"[data] {name}: {target.stat().st_size // 1024} KB  sha256={sha256(target)[:12]}")


def sha256(path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def corpus_text() -> str:
    """The corpus as one string, with Windows line endings normalised (SelfGraph versions CRLF as a new source)."""
    doc = json.loads((config.DATA / "graphrag-bench" / "medical_corpus.json").read_text(encoding="utf-8"))
    return doc["context"].replace("\r\n", "\n").replace("\r", "\n").lstrip("﻿")


@dataclass(frozen=True)
class Question:
    id: str
    question: str
    answer: str
    type: str
    evidence: list[str]
    evidence_relations: list[str]


def _as_list(raw) -> list[str]:
    """The dataset stores lists as Python-literal strings, sometimes as a plain sentence."""
    if isinstance(raw, list):
        return [str(x) for x in raw]
    if not raw:
        return []
    try:
        value = ast.literal_eval(raw)
        return [str(x) for x in value] if isinstance(value, (list, tuple)) else [str(value)]
    except (ValueError, SyntaxError):
        return [str(raw)]


def questions() -> list[Question]:
    rows = json.loads((config.DATA / "graphrag-bench" / "medical_questions.json").read_text(encoding="utf-8"))
    return [Question(r["id"], r["question"], r["answer"], r["question_type"],
                     _as_list(r.get("evidence")), _as_list(r.get("evidence_relations"))) for r in rows]


def subset(limit: int | None) -> list[Question]:
    """All questions, or a fixed stratified sample: every question type keeps its share, same picks on every run."""
    import random

    qs = questions()
    if not limit or limit >= len(qs):
        return qs
    rng = random.Random(42)
    by_type: dict[str, list[Question]] = {}
    for q in qs:
        by_type.setdefault(q.type, []).append(q)
    picked = []
    for t, group in sorted(by_type.items()):
        n = max(1, round(limit * len(group) / len(qs)))
        picked += rng.sample(group, min(n, len(group)))
    return picked


DEV_PERCENT = 15


def in_dev(qid: str) -> bool:
    """A fixed 15% dev split by hash of the question id: every tuning choice is made on dev, every reported number on
    test. The benchmark ships no official split, so this one is declared here and never changes."""
    return int(hashlib.sha256(qid.encode()).hexdigest()[:8], 16) % 100 < DEV_PERCENT


def select(split: str = "all", limit: int | None = None) -> list[Question]:
    """The split first, then (optionally) a fixed stratified sample of it, so --limit works on dev and test too."""
    qs = questions()
    if split == "dev":
        qs = [q for q in qs if in_dev(q.id)]
    elif split == "test":
        qs = [q for q in qs if not in_dev(q.id)]
    if not limit or limit >= len(qs):
        return qs
    import random

    rng = random.Random(42)
    by_type: dict[str, list[Question]] = {}
    for q in qs:
        by_type.setdefault(q.type, []).append(q)
    picked = []
    for _t, group in sorted(by_type.items()):
        picked += rng.sample(group, min(len(group), max(1, round(limit * len(group) / len(qs)))))
    return picked
