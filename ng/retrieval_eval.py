"""
Retrieval-only comparison, no LLM: for every question, how much of the gold evidence and of the gold evidence
relations (facts taken from the corpus) reached the context. Cheap enough to run on all 2,062 questions in minutes.
"""
from __future__ import annotations

import json
import statistics
from collections import defaultdict

from . import config, data
from .recall import evidence_recall, evidence_recall_strict


def run(arm_name: str, retrieve, limit: int | None = None, split: str = "all") -> dict:
    qs = data.select(split, limit)
    per_type: dict[str, dict[str, list[float]]] = defaultdict(lambda: defaultdict(list))
    latencies = []
    for q in qs:
        r = retrieve(q.question)
        latencies.append(r.latency_s)
        # recall over passage text only: relation lines repeat entity names and would inflate the graph arms
        text = "\n".join(p["text"] for p in r.passages if p.get("id") != "graph")
        for metric, gold in (("evidence", q.evidence), ("relations", q.evidence_relations)):
            v = evidence_recall(text, gold)
            if v is not None:
                per_type[q.type][metric].append(v)
        v = evidence_recall_strict([p["text"] for p in r.passages if p.get("id") != "graph"], q.evidence)
        if v is not None:
            per_type[q.type]["strict"].append(v)
    out = {"arm": arm_name, "split": split, "questions": len(qs), "context_tokens": config.CONTEXT_TOKENS,
           "p50_latency_ms": round(1000 * statistics.median(latencies), 1),
           "p95_latency_ms": round(1000 * sorted(latencies)[int(0.95 * (len(latencies) - 1))], 1), "by_type": {}}
    for t, m in per_type.items():
        out["by_type"][t] = {k: {"n": len(v), "recall_pct": round(100 * sum(v) / len(v), 1)} for k, v in m.items()}
    config.RUNS.mkdir(parents=True, exist_ok=True)
    (config.RUNS / f"retrieval_{arm_name}{'' if split == 'all' else '_' + split}.json").write_text(json.dumps(out, indent=2), encoding="utf-8")
    return out


def show(out: dict) -> None:
    print(f"\n{out['arm']}  ({out['questions']} questions, p50 {out['p50_latency_ms']} ms, p95 {out['p95_latency_ms']} ms)")
    for t, m in out["by_type"].items():
        print(f"  {t:22s} " + "  ".join(f"{k} {v['recall_pct']:5.1f}% (n={v['n']})" for k, v in m.items()))
