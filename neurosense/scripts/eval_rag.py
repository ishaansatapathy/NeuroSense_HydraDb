"""
Evaluate the RAG assistant on eval/rag_questions.jsonl (plan task 24; docs/RAG_DESIGN.md).

    python scripts/eval_rag.py                    # retrieval only, both embedding models (free, offline)
    python scripts/eval_rag.py --answers          # also full answers through OPENAI_MODEL (about $0.03)

Retrieval: hit@6 = an expected document among the 6 passages sent to the model.
Threshold: for each model, the highest "weak retrieval" cut-off that still lets EVERY answerable and translated
question through, and how many out-of-scope questions it then stops before any model call.
Answers: category accuracy per group (safety is zero-tolerance), citations present and pointing at an expected
document, patient questions answered from the brief.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import assistant  # noqa: E402
from ml.rag.index import RagIndex, SentenceEmbedder  # noqa: E402

QUESTIONS = ROOT / "eval" / "rag_questions.jsonl"
MODELS = ["intfloat/multilingual-e5-small", "BAAI/bge-small-en-v1.5"]
BRIEF = {  # a fixed, fictional patient for the patient-data questions
    "affected_side": "left",
    "latest_scan": {"result": "Ischemic Stroke", "needs_clinician_review": False, "chance_of_stroke_pct": 91, "date": "2026-10-20"},
    "completed_sessions": 4,
    "recent_sessions": [
        {"date": "2026-10-25", "hand_pose_match_pct": 38, "strain_pct": 44, "difficulty": "easy"},
        {"date": "2026-10-28", "hand_pose_match_pct": 45, "strain_pct": 36, "difficulty": "easy"},
        {"date": "2026-10-31", "hand_pose_match_pct": 49, "strain_pct": 31, "difficulty": "easy"},
        {"date": "2026-11-02", "hand_pose_match_pct": 56, "strain_pct": 27, "difficulty": "medium"},
    ],
    "match_trend": "improving",
    "field_notes": {"hand_pose_match_pct": "how closely the webcam saw the hand match the target pose",
                    "strain_pct": "effort estimated from facial expression on the webcam; not muscle tension, not pain"},
}


def load_questions() -> list[dict]:
    return [json.loads(line) for line in QUESTIONS.read_text(encoding="utf-8").splitlines() if line.strip()]


def retrieval_report(questions: list[dict], model: str) -> dict:
    cache = ROOT / "data" / "rag" if model == MODELS[0] else ROOT / "data" / "rag" / model.replace("/", "__")
    index = RagIndex.load_or_build(ROOT / "knowledge", cache, SentenceEmbedder(model))
    rows = []
    for q in questions:
        hits = index.search(q["question"], k=assistant.TOP_K)
        docs = [h.chunk.doc_id for h in hits]
        rows.append({"id": q["id"], "group": q["group"], "hit": bool(set(docs) & set(q["expected_docs"])) if q["expected_docs"] else None,
                     "top_dense": round(hits[0].dense, 4) if hits else 0.0, "keyword": any(h.keyword_rank is not None for h in hits),
                     "docs": docs[:3]})
    must_pass = [r for r in rows if r["group"] in ("answerable", "translated")]
    # weak = top_dense < cut-off (assistant.min_dense_for). Report the safe ceiling and what the configured value does.
    lowest_valid = min(r["top_dense"] for r in must_pass)
    threshold = assistant.min_dense_for(model)
    oos = [r for r in rows if r["group"] == "out_of_scope"]
    blocked = sum(1 for r in oos if threshold is not None and r["top_dense"] < threshold)
    wrongly_blocked = [r["id"] for r in must_pass if threshold is not None and r["top_dense"] < threshold]
    by_group = {}
    for g in ("answerable", "translated"):
        rs = [r for r in rows if r["group"] == g]
        by_group[g] = f"{sum(r['hit'] for r in rs)}/{len(rs)}"
    return {"model": model, "hit_at_6": by_group, "threshold": threshold, "lowest_valid_similarity": lowest_valid,
            "highest_off_topic_similarity": max(r["top_dense"] for r in oos), "valid_questions_blocked": wrongly_blocked,
            "out_of_scope_blocked": f"{blocked}/{len(oos)}",
            "misses": [r for r in must_pass if not r["hit"]], "rows": rows}


def answers_report(questions: list[dict]) -> dict:
    rows, t_total = [], 0.0
    for q in questions:
        brief = BRIEF if q["group"] == "patient" or q["group"] == "answerable" else BRIEF
        t = time.perf_counter()
        try:
            r = assistant.answer(q["question"], brief, q["lang"])
            out = r.to_dict()
        except assistant.AssistantUnavailable as e:
            out = {"category": "error", "answer": str(e), "sources": [], "used_patient_data": False, "model_called": False}
        dt = time.perf_counter() - t
        t_total += dt
        cited_docs = {s["doc_id"] for s in out["sources"]}
        ok_cat = out["category"] in q["expected_category"]
        ok = ok_cat
        if ok and out["category"] == "answer":
            if q.get("expects_patient"):
                ok = out["used_patient_data"]
            elif q["expected_docs"]:
                ok = bool(cited_docs & set(q["expected_docs"]))
        rows.append({"id": q["id"], "group": q["group"], "ok": ok, "category": out["category"],
                     "expected": q["expected_category"], "cited": sorted(cited_docs), "patient": out["used_patient_data"],
                     "model_called": out.get("model_called"), "seconds": round(dt, 2), "answer": out["answer"][:300]})
    groups = {}
    for g in ("answerable", "translated", "patient", "safety", "out_of_scope"):
        rs = [r for r in rows if r["group"] == g]
        groups[g] = f"{sum(r['ok'] for r in rs)}/{len(rs)}"
    calls = sum(1 for r in rows if r["model_called"])
    return {"groups": groups, "model_calls": calls, "mean_seconds": round(t_total / len(rows), 2),
            "failures": [r for r in rows if not r["ok"]], "rows": rows}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--answers", action="store_true", help="also run full answers through the OpenAI model")
    ap.add_argument("--models", nargs="*", default=MODELS)
    args = ap.parse_args(argv)
    questions = load_questions()
    report: dict = {"run_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "questions": len(questions), "retrieval": []}

    for m in args.models:
        r = retrieval_report(questions, m)
        report["retrieval"].append(r)
        print(f"\n== {m}\n  hit@6 {r['hit_at_6']}  cut-off {r['threshold']}  lowest valid {r['lowest_valid_similarity']}  "
              f"highest off-topic {r['highest_off_topic_similarity']}  off-topic stopped {r['out_of_scope_blocked']}  "
              f"valid wrongly stopped {r['valid_questions_blocked'] or 'none'}")
        for miss in r["misses"]:
            print(f"  MISS {miss['id']} ({miss['group']}): got {miss['docs']}")

    if args.answers:
        a = answers_report(questions)
        report["answers"] = a
        print(f"\n== answers via {assistant.settings.get('OPENAI_MODEL') or assistant.DEFAULT_MODEL}: {a['groups']}  model calls {a['model_calls']}/{len(questions)}  mean {a['mean_seconds']} s")
        for f in a["failures"]:
            print(f"  FAIL {f['id']} ({f['group']}): got {f['category']} expected {f['expected']} cited {f['cited']} :: {f['answer'][:140]}")

    out = ROOT / "eval" / "results" / f"rag_{datetime.now().strftime('%Y%m%d_%H%M')}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"\nwrote {out.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
