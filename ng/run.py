"""
Answer the benchmark questions with one arm and write two files:
  runs/answers_<arm>.json   the official GraphRAG-Bench evaluator's input (id, question, question_type, ground_truth,
                            generated_answer, context)
  runs/costs_<arm>.json     tokens, dollars and latency per question (retrieval + answer), and totals
"""
from __future__ import annotations

import json
import os
import statistics
from concurrent.futures import ThreadPoolExecutor

from . import config, data
from .answer import REFUSAL, answer
from .llm import Reply

RETRY = os.environ.get("ANSWER_RETRY") == "1"


def run(arm: str, retrieve, limit: int | None = None, split: str = "all", workers: int = 8) -> dict:
    qs = data.select(split, limit)
    retrieved = [retrieve(q.question) for q in qs]          # retrieval in order (the graph store is single-threaded)
    with ThreadPoolExecutor(workers) as pool:
        replies = list(pool.map(lambda pair: answer(pair[0].question, pair[1].context), zip(qs, retrieved)))
    retried = 0
    if RETRY:
        # second chance, same rule for every arm: when the answer says the context does not cover the question,
        # retrieve again with twice the budget and answer once more. Both calls are counted in cost and latency.
        redo = [k for k, a in enumerate(replies) if REFUSAL.search(a.text)]
        again = {k: retrieve(qs[k].question, budget=2 * config.CONTEXT_TOKENS) for k in redo}
        with ThreadPoolExecutor(workers) as pool:
            second = dict(zip(redo, pool.map(lambda k: answer(qs[k].question, again[k].context), redo)))
        for k, a2 in second.items():
            a1, r1 = replies[k], retrieved[k]
            replies[k] = Reply(a2.text, a1.tokens_in + a2.tokens_in, a1.tokens_out + a2.tokens_out,
                               a1.cost_usd + a2.cost_usd, a1.latency_s + a2.latency_s, a2.cached)
            again[k].latency_s += r1.latency_s
            retrieved[k] = again[k]
        retried = len(redo)

    rows, costs = [], []
    for q, r, a in zip(qs, retrieved, replies):
        rows.append({"id": q.id, "question": q.question, "question_type": q.type, "ground_truth": q.answer,
                     "generated_answer": a.text, "context": [r.context]})
        costs.append({"id": q.id, "type": q.type, "retrieval_s": round(r.latency_s, 4), "answer_s": round(a.latency_s, 3),
                      "tokens_in": a.tokens_in, "tokens_out": a.tokens_out, "cost_usd": a.cost_usd})
    config.RUNS.mkdir(parents=True, exist_ok=True)
    if config.CONTEXT_TOKENS != 2000:   # other budgets never overwrite the reported 2,000-token runs
        arm = f"{arm}_ctx{config.CONTEXT_TOKENS}"
    from .answer import PROMPT
    if PROMPT != "v1":                      # nor do other answer prompts
        arm = f"{arm}_{PROMPT}"
    if RETRY:
        arm = f"{arm}_retry"
    if limit:                               # a fixed stratified sample is named as one, never mistaken for the split
        arm = f"{arm}_n{limit}"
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
        "retried": retried,
    }
    (config.RUNS / f"costs_{tag}.json").write_text(json.dumps({"summary": summary, "per_question": costs}, indent=1),
                                                    encoding="utf-8")
    return summary
