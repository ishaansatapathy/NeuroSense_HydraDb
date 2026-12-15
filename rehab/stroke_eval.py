"""
Stroke check: does the graph engine still beat vector RAG on the product's own data?

GraphRAG-Bench medical (the public benchmark) is about cancer guidelines. This check runs both retrievers on the
corpus the app actually answers from: the rehab knowledge base cards plus the synthetic demo patient's reports.

It is self-made, so it is weaker evidence than the public benchmark, and it is labelled that way everywhere.
To keep it honest:
  * questions and gold answers are generated from rehab/kb.py by fixed templates (no LLM, no hand-picking), and the
    templates were fixed before any run;
  * one-hop questions (the answer sits on one card) and multi-hop questions (the answer needs links between cards)
    are reported separately, so a win on one type cannot hide a loss on the other;
  * both arms get the same corpus, budget, answer model, prompt (the app's own) and judge (the benchmark's
    answer_correctness through ng/strict_eval.py);
  * vector = the standard baseline: dense ranking of whole documents (every card and report is under 512 tokens, so
    one document is one chunk), taken best-first up to the budget.

    python -m rehab.stroke_eval            # answers for both arms at 1,600 and 500 tokens, then scores, then summary
"""
from __future__ import annotations

import asyncio
import json
import random
import sys
from concurrent.futures import ThreadPoolExecutor

import numpy as np

from ng import config, llm
from ng.tokens import count
from ng.vector import QUERY_PREFIX, embedder

from . import kb
from .ask import SYSTEM

BUDGETS = (1600, 500)
ARMS = ("vector", "graph")


def _imp(k):
    return kb.IMPAIRMENTS[k][0]


def _ex(k):
    return kb.EXERCISES[k]["name"]


def _ev(k):
    return kb.EVIDENCE[k]["title"]


def _prec(k):
    return kb.PRECAUTIONS[k][0]


def _join(xs):
    xs = list(xs)
    return xs[0] if len(xs) == 1 else ", ".join(xs[:-1]) + " and " + xs[-1]


import os

# STROKE_SET=main: the first set (the engine was fixed after its first run, so it is not held out).
# STROKE_SET=holdout: different templates, written after that fix and before any run, run once on the final engine.
SET = os.environ.get("STROKE_SET", "main")
FROZEN = config.ROOT / "rehab" / ("stroke_questions.json" if SET == "main" else f"stroke_questions_{SET}.json")
PREFIX = "stroke" if SET == "main" else f"stroke_{SET}"


def questions() -> list[dict]:
    """The frozen set (written once from the KB, before its first run), so KB additions later do not change it."""
    if FROZEN.exists():
        return json.loads(FROZEN.read_text(encoding="utf-8"))
    return generate() if SET == "main" else generate_holdout()


def generate_holdout() -> list[dict]:
    qs = []

    def add(kind, q, gold):
        qs.append({"id": f"holdout-{len(qs) + 1:03d}", "question_type": kind, "question": q, "ground_truth": gold})

    for x in kb.EXERCISES.values():
        add("One-hop", f"How do I do the exercise '{x['name']}'?", f"{x['name']}: {x['plain']}")
    for x in kb.EXERCISES.values():
        if x["camera"] != "n/a":
            add("One-hop", f"How well can the webcam track the exercise '{x['name']}'?",
                f"Webcam tracking for {x['name']} is rated {x['camera']}.")
    for e in kb.EVIDENCE.values():
        n = f" with {e['n']} participants" if e.get("n") else ""
        add("One-hop", f"What kind of study is '{e['title']}', and how strong is its evidence?",
            f"{e['title']} is a {e['design']} from {e['year']}{n}; evidence strength: {e['strength']}.")
    for x in kb.EXERCISES.values():
        imps = [i for i in x["targets"] if kb.IMPAIRMENTS[i][1]]
        if imps:
            add("Multi-hop", f"Which impairments does '{x['name']}' target, and how does the app measure them?",
                " ".join(f"It targets {_imp(i).lower()}, measured by {_join(kb.MEASUREMENTS[m][0] for m in kb.IMPAIRMENTS[i][1])}."
                         for i in imps))
    for imp in kb.IMPAIRMENTS:
        sites = [s for s, v in kb.LESION_SITES.items() if imp in v[1]]
        if sites:
            add("Multi-hop", f"Which lesion sites can cause '{_imp(imp)}'?",
                f"{_imp(imp)} can come from a stroke in {_join(kb.LESION_SITES[s][0] for s in sites)}.")
    for prec in kb.PRECAUTIONS:
        exs = [k for k, x in kb.EXERCISES.items() if prec in x["blocked_by"]]
        studies = sorted({ev for k in exs for ev in kb.EXERCISES[k]["evidence"]})
        if studies:
            add("Multi-hop", f"Which studies support the exercises that '{_prec(prec)}' blocks?",
                f"{_prec(prec)} blocks {_join(map(_ex, exs))}, supported by {_join(map(_ev, studies))}.")
    for imp in kb.IMPAIRMENTS:
        precs = sorted({p for x in kb.EXERCISES.values() if imp in x["targets"] for p in x["blocked_by"]})
        if precs:
            add("Multi-hop", f"Which precautions can block exercises that target '{_imp(imp)}'?",
                f"Exercises for {_imp(imp).lower()} can be blocked by {_join(map(_prec, precs))}.")
    return qs


def generate() -> list[dict]:
    qs = []

    def add(kind, q, gold):
        qs.append({"id": f"stroke-{len(qs) + 1:03d}", "question_type": kind, "question": q, "ground_truth": gold})

    # one hop: the answer is on one card
    for k, x in kb.EXERCISES.items():
        add("One-hop", f"What is the recommended dose for the exercise '{x['name']}'?",
            f"The dose for {x['name']} is {x['dose']}.")
    for k, (name, how, unit) in kb.MEASUREMENTS.items():
        add("One-hop", f"How does the app measure '{name}'?", f"{name} is measured by {how}, in {unit}.")
    for k, (name, effect) in kb.PRECAUTIONS.items():
        add("One-hop", f"What does the app do for the precaution '{name}'?", f"For {name}: {effect}")
    for k, e in kb.EVIDENCE.items():
        add("One-hop", f"What did the study '{e['title']}' find?", f"{e['title']} found: {e['quote']}")
    # multi hop: the answer needs the links between cards
    for imp in kb.IMPAIRMENTS:
        exs = [k for k, x in kb.EXERCISES.items() if imp in x["targets"]]
        if not exs:
            continue
        studies = sorted({ev for k in exs for ev in kb.EXERCISES[k]["evidence"]})
        gold = f"Exercises that target {_imp(imp).lower()}: {_join(map(_ex, exs))}."
        if studies:
            gold += f" They are supported by {_join(map(_ev, studies))}."
        add("Multi-hop", f"Which exercises target '{_imp(imp)}', and which studies support them?", gold)
    for prec in kb.PRECAUTIONS:
        exs = [k for k, x in kb.EXERCISES.items() if prec in x["blocked_by"]]
        if exs:
            add("Multi-hop", f"Which exercises should not be done when '{_prec(prec)}' applies?",
                f"When {_prec(prec).lower()} applies, do not do {_join(map(_ex, exs))}.")
    for ev in kb.EVIDENCE:
        exs = [k for k, x in kb.EXERCISES.items() if ev in x["evidence"]]
        if exs:
            add("Multi-hop", f"Which exercises are supported by '{_ev(ev)}'?",
                f"{_ev(ev)} supports {_join(map(_ex, exs))}.")
    for site, (name, imps, side) in kb.LESION_SITES.items():
        exs = sorted({k for k, x in kb.EXERCISES.items() if set(x["targets"]) & set(imps)}, key=list(kb.EXERCISES).index)
        gold = (f"A stroke in the {name.lower()} usually affects the {side} side and causes "
                f"{_join(_imp(i).lower() for i in imps)}.")
        if exs:
            gold += f" Exercises that target these: {_join(map(_ex, exs))}."
        add("Multi-hop", f"What does a stroke in the '{name}' usually cause, and which exercises target it?", gold)
    return qs


def _corpus():
    from .app import _load
    from .engine import kb_docs, report_docs

    rdocs, _ = report_docs(_load("demo")["reports"])
    return rdocs + kb_docs()


class DocVector:
    """The standard baseline on this corpus: whole documents by dense similarity, best-first up to the budget."""

    def __init__(self, docs):
        self.docs = docs
        self.vecs = embedder().encode([d.text for d in docs], normalize_embeddings=True).astype("float32")

    def retrieve(self, query: str, budget: int) -> list[str]:
        q = embedder().encode([QUERY_PREFIX + query], normalize_embeddings=True).astype("float32")[0]
        out, used = [], 0
        for i in np.argsort(-(self.vecs @ q)):
            cost = count(self.docs[i].text)
            if used + cost > budget:
                if out:
                    break
                continue
            out.append(self.docs[i].text)
            used += cost
        return out


def answers() -> None:
    from ng.factgraph import Corpus

    from . import graph as rg
    from .engine import _patient_facts, build

    docs = _corpus()
    facts = asyncio.run(_patient_facts("demo"))
    kbf = rg.kb_facts()
    ents = [{"id": e["id"], "name": e["name"], "type": e.get("type"), "aliases": e.get("aliases") or []}
            for e in (facts.get("entities") or []) + kbf["entities"]]
    rels = [(r["from_entity"], r["to_entity"], r["type"]) for r in (facts.get("relations") or []) + kbf["relations"]]
    g = build(Corpus(docs, ents, rels))   # exactly what the app runs
    vec = DocVector(docs)
    qs = questions()
    print(f"[stroke] {len(qs)} questions: " + ", ".join(f"{t} {sum(q['question_type'] == t for q in qs)}"
                                                      for t in ("One-hop", "Multi-hop")), flush=True)

    def ctx(arm, q, budget):
        if arm == "graph":
            return [p["text"] for p in g.fusion(q, budget, mode="rrf").passages]
        return vec.retrieve(q, budget)

    for budget in BUDGETS:
        for arm in ARMS:
            contexts = [ctx(arm, q["question"], budget) for q in qs]

            def one(i):
                q, c = qs[i], contexts[i]
                context = "\n\n".join(f"[{n}] {t}" for n, t in enumerate(c, 1))
                r = llm.chat(SYSTEM, f"Context:\n{context}\n\nQuestion: {q['question']}\n\nAnswer in English:",
                             max_tokens=350)
                return {**q, "generated_answer": r.text, "context": c, "usd": r.cost_usd}

            with ThreadPoolExecutor(8) as ex:
                rows = list(ex.map(one, range(len(qs))))
            tag = f"{PREFIX}_{arm}_b{budget}"
            (config.RUNS / f"answers_{tag}.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1),
                                                             encoding="utf-8")
            print(f"[stroke] {tag}: {len(rows)} answers, ${sum(r['usd'] for r in rows):.4f}, context tokens "
                  f"{np.mean([sum(count(t) for t in r['context']) for r in rows]):.0f}", flush=True)


def summary() -> str:
    lines = ["| Budget | Arm | One-hop | Multi-hop | **All** |", "|---|---|---|---|---|"]
    notes = []
    for budget in BUDGETS:
        per = {}
        for arm in ARMS:
            d = json.loads((config.RUNS / f"strict_{PREFIX}_{arm}_b{budget}.json").read_text(encoding="utf-8"))
            per[arm] = {r["id"]: (r["type"], r.get("answer_correctness")) for r in d["per_question"]}
            assert d["summary"]["failed"] == 0, d["summary"]
            row = []
            for t in ("One-hop", "Multi-hop", None):
                v = [s for ty, s in per[arm].values() if t is None or ty == t]
                row.append(f"{100 * sum(v) / len(v):.1f}")
            lines.append(f"| {budget} | {arm} | {row[0]} | {row[1]} | **{row[2]}** |")
        for t in ("One-hop", "Multi-hop", None):
            ids = [i for i, (ty, _) in per["graph"].items() if t is None or ty == t]
            d = [100 * (per["graph"][i][1] - per["vector"][i][1]) for i in ids]
            random.seed(0)
            bs = sorted(sum(random.choice(d) for _ in d) / len(d) for _ in range(2000))
            notes.append(f"- {budget} tokens, {t or 'all'}: graph - vector {np.mean(d):+.1f} "
                         f"(95% CI [{bs[50]:+.1f}, {bs[1949]:+.1f}]; {sum(x > 0 for x in d)} wins, "
                         f"{sum(x < 0 for x in d)} losses, n={len(d)})")
    return "\n".join(lines + [""] + notes)


if __name__ == "__main__":
    step = sys.argv[1] if len(sys.argv) > 1 else "all"
    if step in ("answers", "all"):
        answers()
    if step in ("score", "all"):
        from ng.score import strict

        for budget in BUDGETS:
            for arm in ARMS:
                strict(f"{PREFIX}_{arm}_b{budget}")
    if step in ("summary", "all"):
        print(summary())
