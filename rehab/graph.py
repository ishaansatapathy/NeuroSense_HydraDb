"""
The rehab graph lives in HydraDB and is written and read through SelfGraph.

  namespace rehab_kb         the curated knowledge base (rehab/kb.py) as typed facts: LesionSite -AFFECTS->
                             Impairment -MEASURED_BY-> Measurement; Exercise -TARGETS-> Impairment;
                             Exercise -SUPPORTED_BY-> Study (with the quote; "Evidence" is a reserved SelfGraph type); Exercise -BLOCKED_BY-> Precaution.
  namespace patient_<id>     one per patient: each report is a SelfGraph source, extracted by the LLM with a clinical
                             schema, dated with event_time, with phone numbers and ID-like strings redacted before
                             anything is stored. Dropping the namespace erases the patient (DPDP right to erasure).

The planner (rehab/plan.py) reads both: the patient's facts and the KB's paths.
"""
from __future__ import annotations

import asyncio
import datetime as dt
from contextlib import asynccontextmanager

from selfgraph import LLMConfig, Schema, SelfGraph

from ng import config
from ng.graph import store

from . import kb

KB_NAMESPACE = "rehab_kb"
DAY0 = dt.date(2020, 1, 1)  # reports carry day offsets only; real dates are never stored

KB_SCHEMA = Schema(
    entities=[{"name": n} for n in ("LesionSite", "Impairment", "Measurement", "Exercise", "Study", "Precaution")],
    relations=[{"type": t} for t in ("AFFECTS", "MEASURED_BY", "TARGETS", "SUPPORTED_BY", "BLOCKED_BY")],
)

PATIENT_SCHEMA = Schema(
    entities=[
        {"name": "Lesion", "aliases": ["infarct", "gliosis", "haemorrhage", "lacune"]},
        {"name": "BrainRegion", "aliases": ["lobe", "territory", "capsule", "ganglia"]},
        {"name": "Condition", "aliases": ["disease", "diagnosis", "disorder"]},
        {"name": "Drug", "aliases": ["medication", "tablet", "injection"]},
        {"name": "Finding", "aliases": ["sign", "symptom", "impression"]},
        {"name": "LabValue", "aliases": ["lab result", "vital sign", "measurement"]},
        {"name": "Test", "aliases": ["scan", "imaging", "ECG", "echo"]},
    ],
    relations=[{"type": t} for t in ("LOCATED_IN", "TREATS", "SHOWS", "HAS_VALUE", "CAUSES", "RELATED_TO")],
)
PATIENT_INSTRUCTIONS = {
    "entities": ("The text is one de-identified medical report of a stroke patient. Extract lesions with their side "
                 "and brain region, conditions, drugs with dose, abnormal findings and lab or vital values. Keep 'left' "
                 "or 'right' in the name of lesions and regions. Never extract person names, IDs or places."),
    "relations": "Relate lesions to brain regions (LOCATED_IN), drugs to conditions (TREATS), tests to findings (SHOWS).",
}
# masked before storage, on top of SelfGraph's own secret patterns
PHI_PATTERNS = [r"\b\+?\d[\d -]{8,}\d\b", r"\b[A-Z]{2,}[A-Z0-9_/-]*\d{4,}\b", r"\b(?:OPD|IPD|MRD|UHID)[\s:#.-]*\w+\b"]

_KIND = {"site": "LesionSite", "imp": "Impairment", "m": "Measurement", "ex": "Exercise", "ev": "Study", "prec": "Precaution"}


def gid(key: str) -> str:
    """kb key ('ex:open_hand') -> SelfGraph entity id ('exercise:open-hand')."""
    prefix, name = key.split(":", 1)
    return f"{_KIND[prefix].lower()}:{name.replace('_', '-')}"


def key_of(entity_id: str) -> str:
    t, name = entity_id.split(":", 1)
    rev = {v.lower(): k for k, v in _KIND.items()}
    return f"{rev[t]}:{name.replace('-', '_')}"


@asynccontextmanager
async def open_ns(namespace: str, schema: Schema, with_llm: bool = False):
    llm = LLMConfig(provider="openai", model=config.LLM_MODEL, api_key=config.openai_key(), concurrency=4) if with_llm else None
    g = SelfGraph(store(), llm=llm, schema=schema, resolver="exact", namespace=namespace,
                  llm_tasks={"preferences": {"enabled": False}, "decisions": {"enabled": False}},
                  instructions=PATIENT_INSTRUCTIONS if with_llm else None)
    async with g:
        yield g


def kb_facts() -> dict:
    ents, rels = [], []

    def ent(key, name, **props):
        ents.append({"id": gid(key), "type": _KIND[key.split(":")[0]], "name": name,
                     "properties": {k: v for k, v in props.items() if v is not None}})

    def rel(a, t, b, quote=None, source="rehab-kb"):
        r = {"from_entity": gid(a), "type": t, "to_entity": gid(b)}
        r["evidence"] = [{"source_id": source, **({"quote": quote} if quote else {})}]
        rels.append(r)

    for k, e in kb.EVIDENCE.items():
        ent(k, e["title"], year=e["year"], design=e["design"], strength=e["strength"], url=e["url"], quote=e["quote"],
            n=e.get("n"))
    for k, (name, how, unit) in kb.MEASUREMENTS.items():
        ent(k, name, how=how, unit=unit)
    for k, (name, measures) in kb.IMPAIRMENTS.items():
        ent(k, name)
        for m in measures:
            rel(k, "MEASURED_BY", m)
    for k, (name, effect) in kb.PRECAUTIONS.items():
        ent(k, name, effect=effect)
    for k, (name, imps, side) in kb.LESION_SITES.items():
        ent(k, name, affected_side=side)
        for i in imps:
            rel(k, "AFFECTS", i)
    for k, x in kb.EXERCISES.items():
        ent(k, x["name"], plain=x["plain"], region=x["region"], dose=x["dose"], camera=x["camera"], status=x["status"],
            note=x.get("note"), replaces=x.get("replaces"), measure=x.get("measure"))
        for i in x["targets"]:
            rel(k, "TARGETS", i)
        for ev in x["evidence"]:
            rel(k, "SUPPORTED_BY", ev, quote=kb.EVIDENCE[ev]["quote"], source=ev)
        for p in x["blocked_by"]:
            rel(k, "BLOCKED_BY", p)
    return {"entities": ents, "relations": rels}


async def build_kb() -> dict:
    facts = kb_facts()
    async with open_ns(KB_NAMESPACE, KB_SCHEMA) as g:
        res = await g.insert.facts(facts, source_id="rehab-kb")
    return {"entities": len(facts["entities"]), "relations": len(facts["relations"]),
            "warnings": len(res.warnings or [])}


async def ingest_patient(pid: str, reports: list[dict], replace: bool = False) -> dict:
    ns = f"patient_{pid}"
    out = {"namespace": ns, "reports": 0, "entities": 0, "relations": 0}
    async with open_ns(ns, PATIENT_SCHEMA, with_llm=True) as g:
        if replace:
            await g.drop_namespace()
        sem = asyncio.Semaphore(4)

        async def one(i, r):
            async with sem:
                res = await g.insert.text(r["text"], source_id=f"report-{i:02d}",
                                          event_time=DAY0 + dt.timedelta(days=int(r.get("day") or 0)),
                                          metadata={"report": r["name"], "kind": r.get("kind", "")},
                                          redact=PHI_PATTERNS)
                out["reports"] += 1
                out["entities"] += len(res.entities or [])
                out["relations"] += len(res.relations or [])

        await asyncio.gather(*(one(i, r) for i, r in enumerate(reports)))
    return out


async def patient_facts(pid: str) -> dict:
    async with open_ns(f"patient_{pid}", PATIENT_SCHEMA) as g:
        return await g.export_facts()


async def erase_patient(pid: str) -> dict:
    async with open_ns(f"patient_{pid}", PATIENT_SCHEMA) as g:
        return await g.drop_namespace()


async def kb_paths(impairment_keys: list[str]) -> dict:
    """For each impairment: the exercises that target it, their evidence and blocks, read live from HydraDB."""
    out = {}
    async with open_ns(KB_NAMESPACE, KB_SCHEMA) as g:
        for ik in impairment_keys:
            res = await g.neighbors(gid(ik), depth=1, direction="in", types=["TARGETS"], limit=50)
            exs = []
            for nb in res.neighbors:
                ex_id = nb.entity.id
                det = await g.neighbors(ex_id, depth=1, direction="out", types=["SUPPORTED_BY", "BLOCKED_BY"], limit=50)
                kinds = {r.to_entity: r.type for r in det.relations}
                exs.append({"exercise": key_of(ex_id),
                            "evidence": [key_of(n.entity.id) for n in det.neighbors if kinds.get(n.entity.id) == "SUPPORTED_BY"],
                            "blocked_by": [key_of(n.entity.id) for n in det.neighbors if kinds.get(n.entity.id) == "BLOCKED_BY"]})
            out[ik] = exs
    return out
