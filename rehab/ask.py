"""
"Why this exercise?" questions, answered by graph RAG over two HydraDB namespaces through SelfGraph:
the patient's own reports (patient_<id>: source passages + extracted relations) and the rehab knowledge base
(rehab_kb: exercises, studies, precautions and the paths between them).

Guards, all deterministic:
  * medication-change and emergency questions are refused before any retrieval (fixed text, no LLM);
  * the answer must cite [n] that exist in the context; unknown numbers are an error, uncited sentences are counted;
  * the answer is never shown without the context it cites.
"""
from __future__ import annotations

import re
import time

from ng import llm

from . import graph

MEDICATION = re.compile(
    r"\b(stop|start|increase|decrease|reduce|skip|change|double|halve|switch|quit)\b.{0,40}\b(medicine|medication|tablet|"
    r"dose|drug|pill|acitrom|acenocoumarol|warfarin|apixaban|blood thinner|insulin|amiodarone|cordarone|metoprolol)\b"
    r"|\bshould i (take|stop)\b|\b(dawai|dawa|goli)\b.{0,30}\b(band|chhod|badha|kam)\b", re.I)
EMERGENCY = re.compile(r"\b(chest pain|can'?t speak|cannot speak|face droop\w*|sudden weakness|faint\w*|unconscious|"
                       r"seizure|fit\b|vision loss)\b", re.I)

SYSTEM = (
    "You explain a stroke rehab plan to a patient, family member or therapist. Use only the numbered context. Cite the "
    "items you use as [n]. If the context does not answer the question, say so plainly. Never advise on medicines or "
    "doses. Use short, plain sentences. Answer in the language of the question (English, Hindi or Hinglish)."
)


async def ask(pid: str, question: str, reports: list[dict] | None = None, budget: int = 1600) -> dict:
    t0 = time.perf_counter()
    if EMERGENCY.search(question):
        return {"refused": True, "answer": "This may be an emergency. Call 108 (India) or your local emergency number "
                "now. Do not wait for the app.", "context": [], "latency_ms": 0}
    if MEDICATION.search(question):
        return {"refused": True, "answer": "Changes to medicines must be decided by your doctor. The app does not "
                "advise on medicines or doses. Please ask the doctor who prescribed them.", "context": [], "latency_ms": 0}

    # Hindi/Hinglish questions: one cached LLM call turns them into an English search query for the graph
    query = llm.chat("Rewrite the question as a short English search query of medical keywords. Output only the query.",
                     question, max_tokens=40).text.strip() or question
    items: list[dict] = []
    # deterministic findings first: what the rules found in the reports, with the report and its quote
    from . import kb, rules

    seen = set()
    for f in rules.scan_reports(reports or []).findings:
        if f.kind == "precaution" and f.id not in seen:
            seen.add(f.id)
            items.append({"n": len(items) + 1, "from": "Patient record (rule)", "kind": "rule",
                          "text": f"{kb.PRECAUTIONS[f.id][0]}: {kb.PRECAUTIONS[f.id][1]} Found in {f.report}"
                                  f"{'' if f.day is None else ', day ' + str(f.day)}: \"{f.quote}\""})
    for ns, schema, label in ((f"patient_{pid}", graph.PATIENT_SCHEMA, "Patient record"),
                              (graph.KB_NAMESPACE, graph.KB_SCHEMA, "Rehab knowledge base")):
        try:
            async with graph.open_ns(ns, schema) as g:
                # seed with SelfGraph's entity search, then walk: retrieve(query) alone scans every entity (slow)
                hits = await g.search(query, k=10, kinds=["entity"])
                ids = [h.id for h in hits.hits]
                if not ids:
                    continue
                r = await g.retrieve(entity_ids=ids, budget_tokens=budget // 2, numbered=True)
        except Exception as e:  # a missing patient graph should not hide the knowledge base
            items.append({"n": len(items) + 1, "from": label, "text": f"(not available: {str(e)[:80]})"})
            continue
        for line in (r.context or "").splitlines():
            m = re.match(r"^(SOURCE|GRAPH) #\d+ \| (.*)$", line.strip())
            if m:
                items.append({"n": len(items) + 1, "from": label, "kind": m.group(1).lower(), "text": m.group(2)})
    t_ret = time.perf_counter() - t0
    context = "\n".join(f"[{i['n']}] ({i['from']}) {i['text']}" for i in items)
    reply = llm.chat(SYSTEM, f"Context:\n{context}\n\nQuestion: {question}\n\nAnswer:", max_tokens=350)

    cited = {int(n) for n in re.findall(r"\[(\d+)\]", reply.text)}
    unknown = sorted(n for n in cited if n < 1 or n > len(items))
    sentences = [s for s in re.split(r"(?<=[.!?])\s+", reply.text.strip()) if len(s.split()) > 3]
    uncited = [s for s in sentences if not re.search(r"\[\d+\]", s)]
    return {"refused": False, "answer": reply.text, "context": items, "search_query": query,
            "citations": {"cited": sorted(cited), "unknown": unknown, "uncited_sentences": len(uncited),
                          "ok": not unknown},
            "latency_ms": round(1000 * (time.perf_counter() - t0)), "retrieval_ms": round(1000 * t_ret),
            "usd": round(reply.cost_usd, 6)}
