"""
"Why this exercise?" questions, answered by the same graph retriever that won the benchmark (rehab/engine.py),
built over the patient's reports + their SelfGraph extraction in HydraDB (patient_<id>) and the rehab knowledge base
(exercises, studies, precautions and the paths between them). If that engine cannot be built, the plain SelfGraph
walk over both HydraDB namespaces answers instead.

Guards, all deterministic:
  * medication-change and emergency questions are refused before any retrieval (fixed text, no LLM);
  * the answer must cite [n] that exist in the context; unknown numbers are an error;
  * every exercise, study, precaution or impairment a sentence names must be named by an item it cites
    (rehab/verify.py); otherwise one repair call, and whatever still fails comes back marked per sentence;
  * the answer is never shown without the context it cites.
"""
from __future__ import annotations

import re
import time

from ng import llm
from ng.answer import REFUSAL

from . import graph

MEDICATION = re.compile(
    r"\b(stop|start|increase|decrease|reduce|skip|change|double|halve|switch|quit)\b.{0,40}\b(medicine|medication|tablet|"
    r"dose|drug|pill|acitrom|acenocoumarol|warfarin|apixaban|blood thinner|insulin|amiodarone|cordarone|metoprolol)\b"
    r"|\bshould i (take|stop)\b|\b(dawai|dawa|goli)\b.{0,30}\b(band|chhod|badha|kam)\b", re.I)
EMERGENCY = re.compile(r"\b(chest pain|can'?t speak|cannot speak|face droop\w*|sudden weakness|faint\w*|unconscious|"
                       r"seizure|fit\b|vision loss)\b", re.I)

SYSTEM = (
    "You explain a stroke rehab plan to a patient, family member or therapist. Use only the numbered context. End every "
    "sentence that states a fact with the [n] it comes from, and name a thing (an exercise, a study, a finding) only if "
    "the item you cite says so about that thing; do not combine items into a claim neither makes. Answer directly and "
    "briefly. If the context supports only "
    "part of the answer, give that part; say that the context does not cover the question only when nothing in it is "
    "relevant. Never recommend an activity, amount or change that the context does not state: report what the context "
    "says (for example how the patient walks now) and suggest asking the therapist. Never advise on medicines or doses. "
    "Address the patient as 'aap' or 'you', never with gendered words. Use short, plain sentences."
)


async def _walk(query: str, pid: str, k: int, budget: int, start: int) -> list[dict]:
    """Graph context from the patient's namespace and the rehab knowledge base: SelfGraph entity search seeds the
    walk (retrieve(query) alone scans every entity, which is slow), then retrieve() expands from those entities."""
    items: list[dict] = []
    for ns, schema, label in ((f"patient_{pid}", graph.PATIENT_SCHEMA, "Patient record"),
                              (graph.KB_NAMESPACE, graph.KB_SCHEMA, "Rehab knowledge base")):
        try:
            async with graph.open_ns(ns, schema) as g:
                hits = await g.search(query, k=k, kinds=["entity"])
                ids = [h.id for h in hits.hits]
                if not ids:
                    continue
                r = await g.retrieve(entity_ids=ids, budget_tokens=budget // 2, numbered=True)
        except Exception as e:  # a missing patient graph should not hide the knowledge base
            items.append({"n": start + len(items) + 1, "from": label, "text": f"(not available: {str(e)[:80]})"})
            continue
        for line in (r.context or "").splitlines():
            m = re.match(r"^(SOURCE|GRAPH) #\d+ \| (.*)$", line.strip())
            if m:
                items.append({"n": start + len(items) + 1, "from": label, "kind": m.group(1).lower(), "text": m.group(2)})
    return items


_HINGLISH = re.compile(r"\b(kya|kyu|kyun|kaise|kaisa|kaun|kab|kitna|kitne|mujhe|mera|meri|mere|hai|hain|hoga|"
                       r"chahiye|karna|karu|karoon|karun|nahi|nahin|roz|haath|ungli|kandha|dard|theek|abhi|aur|"
                       r"lekin|wala|wali|kar|kare|kro|kru)\b", re.I)


def language(question: str) -> str:
    """Which language to answer in. The model follows an explicit instruction far more reliably than 'match the
    question', which on Hinglish input mostly came back in English."""
    if re.search(r"[ऀ-ॿ]", question):
        return "Hindi in Devanagari script"
    if len(_HINGLISH.findall(question)) >= 2:
        return "Hinglish (Hindi in Latin script, the way the question is written; keep medical terms in English)"
    return "English"


async def _context(pid: str, reports: list[dict], query: str, budget: int, start: int) -> tuple[list[dict], str]:
    """The benchmark engine on this patient (rehab/engine.py); the plain HydraDB walk if it cannot be built."""
    from . import engine

    try:
        return await engine.retrieve(pid, reports, query, budget, start), "factgraph"
    except Exception:  # noqa: BLE001 - never leave the patient without an answer path
        return await _walk(query, pid, k=10 if budget <= 1600 else 25, budget=budget, start=start), "walk"


async def ask(pid: str, question: str, reports: list[dict] | None = None, budget: int = 1600) -> dict:
    t0 = time.perf_counter()
    if EMERGENCY.search(question):
        return {"refused": True, "answer": "This may be an emergency. Call 108 (India) or your local emergency number "
                "now. Do not wait for the app.", "context": [], "latency_ms": 0}
    if MEDICATION.search(question):
        return {"refused": True, "answer": "Changes to medicines must be decided by your doctor. The app does not "
                "advise on medicines or doses. Please ask the doctor who prescribed them.", "context": [], "latency_ms": 0}

    # Hindi/Hinglish questions: one cached LLM call turns them into an English search query for the graph. English
    # questions go to the engine as asked, as on the benchmark (no extra call, no extra second).
    lang = language(question)
    query = question if lang == "English" else (llm.chat(
        "Rewrite the question as a short English search query of medical keywords. Output only the query.",
        question, max_tokens=40).text.strip() or question)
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
    rule_items = list(items)
    found, retriever = await _context(pid, reports or [], query, budget, len(rule_items))
    items = rule_items + found
    t_ret = time.perf_counter() - t0

    def prompt(items):
        context = "\n".join(f"[{i['n']}] ({i['from']}) {i['text']}" for i in items)
        return f"Context:\n{context}\n\nQuestion: {question}\n\nAnswer in {lang}:"

    reply = llm.chat(SYSTEM, prompt(items), max_tokens=350)
    second_pass = False
    if REFUSAL.search(reply.text):
        # second pass, the same rule the benchmark runner uses: retrieve again with twice the budget
        wide, _ = await _context(pid, reports or [], query, 2 * budget, len(rule_items))
        if len(wide) > len(found):
            items, second_pass = rule_items + wide, True
            first = reply
            reply = llm.chat(SYSTEM, prompt(items), max_tokens=350)
            reply.cost_usd += first.cost_usd

    # verification (rehab/verify.py): every KB thing a sentence names must be named by an item it cites. If not,
    # one repair call drops or fixes those claims, and the result is checked again; what still fails is returned
    # marked, never silently shown as backed by a source.
    from . import verify

    checks = verify.check(reply.text, items)
    bad = [r for r in checks if r["status"] in ("unsupported", "uncited")]
    repaired = False
    if bad:
        notes = "\n".join(f"- \"{r['sentence']}\": " + (f"the cited items do not mention {', '.join(r['missing'])}"
                          if r["status"] == "unsupported" else "names something without citing an item")
                          for r in bad)
        fix = llm.chat(SYSTEM, prompt(items) + f" {reply.text}\n\nThese sentences are not backed by the items they cite:\n"
                       f"{notes}\nRewrite the answer so that every claim is backed by the item it cites; drop a claim "
                       f"no item makes. Answer in {lang}:", max_tokens=350)
        fix_checks = verify.check(fix.text, items)
        if sum(r["status"] in ("unsupported", "uncited") for r in fix_checks) < len(bad):
            fix.cost_usd += reply.cost_usd
            reply, checks, repaired = fix, fix_checks, True
        else:
            reply.cost_usd += fix.cost_usd

    cited = {int(n) for n in re.findall(r"\[(\d+)\]", reply.text)}
    unknown = sorted(n for n in cited if n < 1 or n > len(items))
    unsupported = [r for r in checks if r["status"] in ("unsupported", "uncited")]
    return {"refused": False, "answer": reply.text, "context": items, "search_query": query, "second_pass": second_pass,
            "retriever": retriever, "language": lang.split(" (")[0],
            "citations": {"cited": sorted(cited), "unknown": unknown, "sentences": checks, "repaired": repaired,
                          "unsupported": len(unsupported), "ok": not unknown and not unsupported},
            "latency_ms": round(1000 * (time.perf_counter() - t0)), "retrieval_ms": round(1000 * t_ret),
            "usd": round(reply.cost_usd, 6)}
