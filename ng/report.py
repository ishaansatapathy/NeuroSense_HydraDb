"""
Collect every number into runs/RESULTS.md, on the held-out TEST split (85%; tuning used only the 15% dev split):
answer accuracy per question type (strict scorer: the benchmark's answer_correctness with its silent failures fixed),
paired bootstrap 95% intervals against both vector baselines on the same questions, evidence recall without any LLM,
cost and latency per question, and the one-off graph build cost.
"""
from __future__ import annotations

import json
import os
import random
from pathlib import Path

from . import config

TYPES = ["Fact Retrieval", "Complex Reasoning", "Contextual Summarize", "Creative Generation"]
ARMS = os.environ.get("ARMS", "vector vector_sent fusion_rrf").split()
BASELINES = [a for a in ("vector", "vector_sent") if a in ARMS]
SPLIT = os.environ.get("SPLIT", "test")


def _load(name: str) -> dict | None:
    p = config.RUNS / name
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


def _tag(arm: str) -> str:
    return arm if SPLIT == "all" else f"{arm}_{SPLIT}"


def per_question(strict: dict) -> dict[str, float]:
    return {r["id"]: float(r["answer_correctness"]) for r in strict.get("per_question", []) if "answer_correctness" in r}


def paired_bootstrap(a: dict[str, float], b: dict[str, float], ids: list[str], n: int = 5000, seed: int = 0):
    ids = [i for i in ids if i in a and i in b]
    if not ids:
        return None
    diffs = [a[i] - b[i] for i in ids]
    rng = random.Random(seed)
    means = sorted(sum(rng.choice(diffs) for _ in diffs) / len(diffs) for _ in range(n))
    return {"n": len(ids), "diff": sum(diffs) / len(diffs), "lo": means[int(0.025 * n)], "hi": means[int(0.975 * n)],
            "wins": sum(d > 0 for d in diffs), "losses": sum(d < 0 for d in diffs)}


def main() -> Path:
    qtype_of = {q["id"]: q["question_type"] for q in json.loads(
        (config.DATA / "graphrag-bench" / "medical_questions.json").read_text(encoding="utf-8"))}
    lines = ["# Results", "",
             f"GraphRAG-Bench medical (commit {config.BENCH_COMMIT}), **{SPLIT} split** "
             "(fixed 85% by hash of question id; all tuning on the other 15%). Answer model and judge: "
             f"{config.LLM_MODEL}. Context budget: {config.CONTEXT_TOKENS} tokens for every arm (a cap: "
             "whole 512-token chunks fill it less fully than sentences, see the prompt-token column). Same corpus text, "
             "prompt and temperature for every arm. `vector` = standard chunk RAG; `vector_sent` = the same sentences "
             "as the graph arm ranked by dense similarity alone (the control); `fusion_rrf` = the graph arm.", ""]

    strict = {a: _load(f"strict_{_tag(a)}.json") for a in ARMS}
    lines += ["## Answer accuracy (answer_correctness x100, strict scorer)", "",
              "| Arm | " + " | ".join(TYPES) + " | All | judged / failed |", "|---|" + "---|" * (len(TYPES) + 2)]
    for a in ARMS:
        s = strict[a]
        if not s:
            continue
        pq = per_question(s)
        cells = []
        for t in TYPES + ["All"]:
            v = [x for i, x in pq.items() if t == "All" or qtype_of.get(i) == t]
            cells.append(f"{100 * sum(v) / len(v):.2f}" if v else "-")
        failed = sum(1 for r in s["per_question"] if "failed" in r)
        lines.append(f"| {a} | " + " | ".join(cells) + f" | {len(pq)} / {failed} |")

    for base in BASELINES:
        if not strict.get(base):
            continue
        b = per_question(strict[base])
        lines += ["", f"## Difference from `{base}`, paired bootstrap 95% interval (points)", "",
                  "| Arm | Question type | n | Difference | 95% interval | wins / losses |", "|---|---|---|---|---|---|"]
        for a in ARMS:
            if a == base or not strict.get(a) or a in BASELINES[:BASELINES.index(base)]:
                continue
            mine = per_question(strict[a])
            for t in TYPES + ["All"]:
                ids = [i for i, q in qtype_of.items() if t == "All" or q == t]
                r = paired_bootstrap(mine, b, ids)
                if r:
                    lines.append(f"| {a} | {t} | {r['n']} | {100 * r['diff']:+.2f} | "
                                 f"[{100 * r['lo']:+.2f}, {100 * r['hi']:+.2f}] | {r['wins']} / {r['losses']} |")

    lines += ["", "## Evidence recall (retrieval only, no LLM): gold evidence sentences found in the context, %", "",
              "| Arm | " + " | ".join(TYPES) + " | p50 / p95 retrieval |", "|---|" + "---|" * (len(TYPES) + 1)]
    for a in ARMS:
        r = _load(f"retrieval_{_tag(a)}.json")
        if r:
            cells = [f"{r['by_type'].get(t, {}).get('evidence', {}).get('recall_pct', '-')}" for t in TYPES]
            lines.append(f"| {a} | " + " | ".join(cells) + f" | {r['p50_latency_ms']} / {r['p95_latency_ms']} ms |")

    lines += ["", "## Cost and latency per question (retrieval + answer)", "",
              "| Arm | Questions | Prompt tokens | USD per question | p50 | p95 |", "|---|---|---|---|---|---|"]
    for a in ARMS:
        c = _load(f"costs_{_tag(a)}.json")
        if c:
            s = c["summary"]
            lines.append(f"| {a} | {s['questions']} | {s['tokens_in_per_question']} | {s['usd_per_question']:.5f} | "
                         f"{s['latency_p50_s']} s | {s['latency_p95_s']} s |")
    build = _load("graph_build_stats.json")
    if build:
        lines += ["", f"Graph build (one-off, SelfGraph + gpt-4o-mini into HydraDB): {build['chunks_done']} chunks in "
                      f"{build['seconds']} s, {build['entities']} entity and {build['relations']} relation extractions."]

    out = config.RUNS / "RESULTS.md"
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(out.read_text(encoding="utf-8"))
    return out


if __name__ == "__main__":
    main()
