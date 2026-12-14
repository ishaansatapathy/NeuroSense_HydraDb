"""
The benchmark engine, run on one patient.

ng/factgraph.py is the retriever that beat chunk vector RAG on GraphRAG-Bench medical (+6.3 on 1,752 test
questions). Here the same class is built from a different corpus:

  texts      the patient's reports (identifiers masked with the same patterns used before HydraDB storage)
             + one card per rehab knowledge-base item (exercise, study, precaution, impairment, measurement, lesion site)
  entities   what SelfGraph extracted from the reports in HydraDB (patient_<id>) + the curated KB entities
  relations  the extracted report relations + the KB paths (TARGETS, SUPPORTED_BY, BLOCKED_BY, AFFECTS, MEASURED_BY)

Retrieval is the benchmark's main arm: personalised PageRank over entity -> sentence links, fused with dense
sentence ranking (RRF). Nothing derived from a report is written to disk; the graph lives in memory per patient and is
rebuilt when the reports or the patient's HydraDB graph change.
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import re
from collections import OrderedDict

from ng.factgraph import Corpus, Doc, FactGraph

from . import graph, kb

KB_LABEL = "Rehab knowledge base"
# the benchmark's settings, except that short documents (every KB card and these reports) stay whole: see
# split_units and runs/strict_stroke_sentunits_* for why
WHOLE_DOC_TOKENS = 200


def build(corpus: Corpus) -> FactGraph:
    return FactGraph(corpus=corpus, cache_embeddings=False, verbose=False, whole_doc_tokens=WHOLE_DOC_TOKENS)
MAX_PATIENTS = 32
_engines: OrderedDict[str, tuple[str, FactGraph, dict]] = OrderedDict()
_locks: dict[str, asyncio.Lock] = {}
_gen: dict[str, int] = {}


def _names(keys) -> str:
    out = []
    for k in keys:
        prefix = k.split(":", 1)[0]
        table = {"imp": kb.IMPAIRMENTS, "m": kb.MEASUREMENTS, "prec": kb.PRECAUTIONS, "ev": kb.EVIDENCE,
                 "ex": kb.EXERCISES, "site": kb.LESION_SITES}[prefix]
        v = table[k]
        out.append(v["title"] if prefix == "ev" else v["name"] if prefix == "ex" else v[0])
    return "; ".join(out)


def kb_docs() -> list[Doc]:
    """One short card per KB item, written so that every linked entity is named in the text (the mention edges)."""
    docs = []
    for k, x in kb.EXERCISES.items():
        t = f"Exercise {x['name']}. How to do it: {x['plain']} It targets {_names(x['targets'])}. Dose: {x['dose']}."
        if x["evidence"]:
            t += f" Supported by {_names(x['evidence'])}."
        if x["blocked_by"]:
            t += f" Do not do it when: {_names(x['blocked_by'])}."
        t += f" How well the webcam can track it: {x['camera']}."
        if x.get("note"):
            t += f" Note: {x['note']}"
        docs.append(Doc(graph.gid(k), t))
    for k, e in kb.EVIDENCE.items():
        n = f", {e['n']} patients" if e.get("n") else ""
        docs.append(Doc(graph.gid(k), f"Study {e['title']} ({e['year']}, {e['design']}{n}, evidence strength "
                                      f"{e['strength']}). It found: {e['quote']}"))
    for k, (name, effect) in kb.PRECAUTIONS.items():
        docs.append(Doc(graph.gid(k), f"Safety precaution {name}. What the app does: {effect}"))
    for k, (name, measures) in kb.IMPAIRMENTS.items():
        docs.append(Doc(graph.gid(k), f"Impairment {name}. The webcam measures it by {_names(measures)}."))
    for k, (name, how, unit) in kb.MEASUREMENTS.items():
        docs.append(Doc(graph.gid(k), f"Measurement {name}. Method: {how}. Unit: {unit}."))
    for k, (name, imps, side) in kb.LESION_SITES.items():
        docs.append(Doc(graph.gid(k), f"Lesion site {name}. A stroke here usually affects the {side} side of the body "
                                      f"and causes {_names(imps)}."))
    return docs


def mask(text: str) -> str:
    for p in graph.PHI_PATTERNS:
        text = re.sub(p, "[masked]", text)
    return text


def report_docs(reports: list[dict]) -> tuple[list[Doc], dict]:
    docs, labels = [], {}
    for i, r in enumerate(reports):
        rid = f"report-{i:02d}"
        docs.append(Doc(rid, mask(r.get("text") or "")))
        day = r.get("day")
        labels[rid] = f"Patient record: {r.get('name') or rid}" + ("" if day is None else f", day {day}")
    return docs, labels


async def _patient_facts(pid: str) -> dict:
    try:
        return await graph.patient_facts(pid)
    except Exception:  # noqa: BLE001 - no patient graph yet (or HydraDB down): the KB graph and the report texts still work
        return {"entities": [], "relations": []}


def _corpus(reports: list[dict], facts: dict) -> tuple[Corpus, dict]:
    rdocs, labels = report_docs(reports)
    kbf = graph.kb_facts()
    ents = [{"id": e["id"], "name": e["name"], "type": e.get("type"), "aliases": e.get("aliases") or []}
            for e in (facts.get("entities") or []) + kbf["entities"]]
    rels = [(r["from_entity"], r["to_entity"], r["type"])
            for r in (facts.get("relations") or []) + kbf["relations"]]
    return Corpus(rdocs + kb_docs(), ents, rels), labels


async def engine(pid: str, reports: list[dict]) -> tuple[FactGraph, dict]:
    """The patient's graph, built once and reused until the reports change or the HydraDB graph is re-ingested or
    erased (app.py calls forget() then), so a question costs no HydraDB round trip. One lock per patient: a build for
    one patient never makes another patient wait. At most MAX_PATIENTS graphs stay in memory, least recently used
    dropped first."""
    key = hashlib.sha1(json.dumps(reports, sort_keys=True, default=str).encode()).hexdigest()
    hit = _engines.get(pid)
    if hit and hit[0] == key:
        _engines.move_to_end(pid)
        return hit[1], hit[2]
    async with _locks.setdefault(pid, asyncio.Lock()):
        hit = _engines.get(pid)   # someone else may have built it while we waited
        if hit and hit[0] == key:
            return hit[1], hit[2]
        gen = _gen.get(pid, 0)
        facts = await _patient_facts(pid)
        corpus, labels = _corpus(reports, facts)
        g = await asyncio.to_thread(build, corpus)
        if _gen.get(pid, 0) == gen:   # not re-ingested or erased meanwhile: safe to keep
            _engines[pid] = (key, g, labels)
            _engines.move_to_end(pid)
            while len(_engines) > MAX_PATIENTS:
                _engines.popitem(last=False)
        return g, labels


def forget(pid: str) -> None:
    """After ingest or erase: drop the graph, and make any build already running for this patient discard its result."""
    _gen[pid] = _gen.get(pid, 0) + 1
    _engines.pop(pid, None)


async def retrieve(pid: str, reports: list[dict], query: str, budget: int, start: int = 0) -> list[dict]:
    """Context items in the same shape as the rest of the Ask flow: n, from, kind, text."""
    g, labels = await engine(pid, reports)
    r = await asyncio.to_thread(g.fusion, query, budget, "rrf")
    return [{"n": start + i + 1, "from": labels.get(p["id"], KB_LABEL), "kind": "graph", "source": p["id"],
             "text": p["text"]} for i, p in enumerate(r.passages)]
