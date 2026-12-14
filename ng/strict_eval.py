"""
Strict scorer: the benchmark's own answer_correctness metric (its prompts, its judge settings, its 0.75/0.25 weights,
its bge-large similarity), with the silent failures of the pinned evaluator fixed. Run inside .venv-eval from the
benchmark checkout (ng/score.py does this).

The pinned evaluator (GraphRAG-Bench issue #61):
  1. parses the judge's TP/FP/FN reply with a bare json.loads, so a reply wrapped in ```json fences scores 0;
  2. lets a validation error escape, which drops the whole sample from the average without a word;
  3. uses a 30 s timeout that cuts long judgements.
Here: fences are stripped and the reply repaired with the evaluator's own JSONHandler, a bad reply is re-asked (up to
3 times), a TP/FP/FN item given as a bare string is kept as a statement, the timeout is 120 s, and a sample that still fails is written down as failed, never dropped or zeroed in
silence. Every arm is scored by this same code, and the per-question scores are kept for paired statistics.

usage: python strict_eval.py <answers.json> <out.json>
"""
from __future__ import annotations

import asyncio
import json
import os
import sys

from langchain_community.embeddings import HuggingFaceBgeEmbeddings
from langchain_openai import ChatOpenAI
from pydantic import SecretStr

from Evaluation.metrics import answer_accuracy as aa
from Evaluation.metrics.rouge import compute_rouge_score
from Evaluation.metrics.utils import JSONHandler

SEED = 42
TRIES = 3


async def factuality(llm, question, answer_stmts, gt_stmts, callbacks, beta) -> float:
    if not answer_stmts and not gt_stmts:
        return 1.0
    examples = "\n".join(f"Input: {json.dumps(ex['input'])}\nOutput: {json.dumps(ex['output'])}"
                         for ex in aa.CORRECTNESS_EXAMPLES)
    prompt = aa.CORRECTNESS_PROMPT_TEMPLATE.format(examples=examples, question=question,
                                                   answer=json.dumps(answer_stmts), ground_truth=json.dumps(gt_stmts))
    last = None
    for _ in range(TRIES):
        response = await llm.ainvoke(prompt, config={"callbacks": callbacks})
        raw = JSONHandler.extract_json_block(response.content.replace("```json", "").replace("```", ""))
        data = JSONHandler.safe_json_parse(raw)
        if isinstance(data, dict):
            # The judge sometimes lists a TP/FP/FN item as a bare string (seen on "the context does not say" answers);
            # keep the statement, mark the reason missing. Dropping these would hide exactly the refusals.
            for k in ("TP", "FP", "FN"):
                if isinstance(data.get(k), list):
                    data[k] = [{"statement": s, "reason": ""} if isinstance(s, str) else s for s in data[k]]
        try:
            c = aa.ClassificationWithReason(**data)
            if c.TP or c.FP or c.FN:
                return aa.fbeta_score(len(c.TP), len(c.FP), len(c.FN), beta)
            last = "empty classification"
        except Exception as e:  # noqa: BLE001 - re-ask, then report
            last = repr(e)
    raise RuntimeError(f"judge reply unusable after {TRIES} tries: {last}")


aa.calculate_factuality = factuality


async def main(src: str, dst: str) -> None:
    judge = os.environ.get("JUDGE_MODEL", "gpt-4o-mini")
    if os.environ.get("JUDGE_BASE_URL"):   # a second judge (e.g. Gemini's OpenAI-compatible endpoint): plain settings
        llm = ChatOpenAI(model=judge, api_key=SecretStr(os.environ["LLM_API_KEY"]), base_url=os.environ["JUDGE_BASE_URL"],
                         temperature=0.0, max_retries=5, timeout=180)
    else:
        llm = ChatOpenAI(model=judge, api_key=SecretStr(os.environ["LLM_API_KEY"]),
                         temperature=0.0, max_retries=5, timeout=120,
                         model_kwargs={"top_p": 1, "seed": SEED, "presence_penalty": 0, "frequency_penalty": 0})
    emb = HuggingFaceBgeEmbeddings(model_name="BAAI/bge-large-en-v1.5")
    rows = json.load(open(src, encoding="utf-8"))
    done = {}
    if os.path.exists(dst):  # resumable
        done = {r["id"]: r for r in json.load(open(dst, encoding="utf-8"))["per_question"] if "answer_correctness" in r}
    sem = asyncio.Semaphore(int(os.environ.get("JUDGE_CONCURRENCY", "8")))

    async def one(r):
        if r["id"] in done:
            return done[r["id"]]
        async with sem:
            err = None
            for _ in range(TRIES):
                try:
                    ac = await aa.compute_answer_correctness(r["question"], r["generated_answer"], r["ground_truth"], llm, emb)
                    rg = await compute_rouge_score(r["generated_answer"], r["ground_truth"])
                    return {"id": r["id"], "type": r["question_type"], "answer_correctness": ac, "rouge": rg}
                except Exception as e:  # noqa: BLE001
                    err = repr(e)[:300]
            return {"id": r["id"], "type": r["question_type"], "failed": err}

    out = []
    tasks = [one(r) for r in rows]
    for i, fut in enumerate(asyncio.as_completed(tasks), 1):
        out.append(await fut)
        if i % 50 == 0 or i == len(tasks):
            print(f"[strict] {i}/{len(tasks)}", flush=True)
            json.dump({"per_question": out}, open(dst, "w", encoding="utf-8"))
    by_type: dict[str, list[float]] = {}
    for r in out:
        if "answer_correctness" in r:
            by_type.setdefault(r["type"], []).append(r["answer_correctness"])
    summary = {t: {"n": len(v), "answer_correctness": round(100 * sum(v) / len(v), 2)} for t, v in sorted(by_type.items())}
    summary["failed"] = sum(1 for r in out if "failed" in r)
    json.dump({"summary": summary, "per_question": sorted(out, key=lambda r: r["id"])}, open(dst, "w", encoding="utf-8"),
              indent=1)
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1], sys.argv[2]))
