"""
Answer the benchmark questions with one arm and write two files:
  runs/answers_<arm>.json   the official GraphRAG-Bench evaluator's input (id, question, question_type, ground_truth,
                            generated_answer, context)
  runs/costs_<arm>.json     tokens, dollars and latency per question (retrieval + answer), and totals
"""
from __future__ import annotations

import json
import statistics
from concurrent.futures import ThreadPoolExecutor

from . import config, data
from .answer import answer


def run(arm: str, retrieve, limit: int | None = None, split: str = "all", workers: int = 8) -> dict:
    qs = data.select(split, limit)
    retrieved = [retrieve(q.question) for q in qs]          # retrieval in order (the graph store is single-threaded)
    with ThreadPoolExecutor(workers) as pool:
        replies = list(pool.map(lambda pair: answer(pair[0].question, pair[1].context), zip(qs, retrieved)))

    rows, costs = [], []
    for q, r, a in zip(qs, retrieved, replies):
        rows.append({"id": q.id, "question": q.question, "question_type": q.type, "ground_truth": q.answer,
                     "generated_answer": a.text, "context": [r.context]})
        costs.append({"id": q.id, "type": q.type, "retrieval_s": round(r.latency_s, 4), "answer_s": round(a.latency_s, 3),
                      "tokens_in": a.tokens_in, "tokens_out": a.tokens_out, "cost_usd": a.cost_usd})
    config.RUNS.mkdir(parents=True, exist_ok=True)
    if config.CONTEXT_TOKENS != 2000:   # other budgets never overwrite the reported 2,000-token runs
        arm = f"{arm}_ctx{config.CONTEXT_TOKENS}"
    if config.LLM_MODEL != "gpt-4o-mini":   # nor do other answer models
        arm = f"{arm}_{config.LLM_MODEL.replace('.', '').replace('-', '')}"
    tag = arm if split == "all" else f"{arm}_{split}"
    (config.RUNS / f"answers_{tag}.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
    total = [c["retrieval_s"] + c["answer_s"] for c in costs]
    summary = {
        "arm": arm, "split": split, "questions": len(qs), "model": config.LLM_MODEL,
        "usd_total": round(sum(c["cost_usd"] for c in costs), 4),
        "usd_per_question": round(sum(c["cost_usd"] for c in costs) / len(costs), 6),
        "tokens_in_per_question": round(statistics.mean(c["tokens_in"] for c in costs), 1),
        "latency_p50_s": round(statistics.median(total), 3),
        "latency_p95_s": round(sorted(total)[int(0.95 * (len(total) - 1))], 3),
    }
    (config.RUNS / f"costs_{tag}.json").write_text(json.dumps({"summary": summary, "per_question": costs}, indent=1),
                                                    encoding="utf-8")
    return summary
