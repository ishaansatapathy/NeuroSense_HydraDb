"""
Report + camera -> rehab plan, with a path behind every line.

  1. Reports: deterministic rules (rehab/rules.py) find precautions and lesion sites, each with its quote; the same
     rules run over the entities SelfGraph extracted into the patient's HydraDB namespace, and the union is kept.
  2. Lesion sites -> impairment HYPOTHESES (rehab_kb: LesionSite -AFFECTS-> Impairment).
  3. Camera baseline -> each hypothesis is CONFIRMED (affected/unaffected ratio below 0.8), NOT CONFIRMED (0.9 or
     above) or stays UNMEASURED. Below 0.1 it is NO MOVEMENT: exercises that need that movement wait for the therapist
     and only mirror practice is shown. Thresholds are ours (inferred) and need clinical review.
  4. Exercises come from HydraDB (Exercise -TARGETS-> Impairment), with their studies (SUPPORTED_BY) and blocks
     (BLOCKED_BY). An exercise blocked by an active precaution is listed with the reason, never silently dropped.
  5. Every recommended exercise carries path cards: source (report quote or camera value) -> impairment -> exercise
     -> study (design, year, strength, one-line quote, link).

The plan is a draft for a therapist to approve. It is not a diagnosis and not medical advice.
"""
from __future__ import annotations

import asyncio
import re
import time

from . import graph, kb, rules

CONFIRM_BELOW = 0.8   # inferred
CLEAR_ABOVE = 0.9     # inferred
NO_MOVEMENT_BELOW = 0.1   # inferred: the affected side moves less than a tenth of the other side
# with no measurable movement, the camera exercises are the therapist's call; mirror practice works without moving the
# affected limb (Cochrane review of mirror therapy, ev:mirror_cochrane), so it is the one shown meanwhile
WITHOUT_MOVEMENT = {"ex:mirror", "ex:face_mirror"}
NO_MOVEMENT_REASON = "No measurable movement yet on the affected side: the therapist decides how to start this"
CHRONIC_AFTER_DAYS = 180
STRENGTH_ORDER = {"Strong": 0, "Limited": 1, "Programme": 2, "Assessment item": 3, "None": 4}

DATA_FLAG_PATTERNS = [
    (r"haemolys\w*|hemolys\w*", "A lab sample was haemolysed; those values are unreliable until repeated."),
    (r"conflicts with every other report|sex as male", "Reports disagree on basic details (sex/age): records may be mixed or mistyped."),
    (r"unclear|illegible", "Part of a handwritten report could not be read; a person must check it."),
    (r"films only|no written report", "Some imaging has films only, without a radiologist's report."),
]


def _entity_text(facts: dict) -> str:
    return "\n".join(f"{e.get('type')}: {e.get('name')}" for e in facts.get("entities", []))


def _measure_status(imp: str, baseline: dict) -> tuple[str, list[dict]]:
    measures = kb.IMPAIRMENTS[imp][1]
    seen = []
    for m in measures:
        v = baseline.get(m)
        if not v or v.get("ratio") is None:
            continue
        seen.append({"measure": m, "name": kb.MEASUREMENTS[m][0], **v})
    if not seen:
        return "unmeasured", []
    worst = min(s["ratio"] for s in seen)
    if worst < NO_MOVEMENT_BELOW:
        return "no_movement", seen
    if worst < CONFIRM_BELOW:
        return "confirmed", seen
    if worst >= CLEAR_ABOVE:
        return "not_confirmed", seen
    return "borderline", seen


def _study(ev: str) -> dict:
    e = kb.EVIDENCE[ev]
    return {"id": ev, "title": e["title"], "year": e["year"], "design": e["design"], "strength": e["strength"],
            "n": e.get("n"), "quote": e["quote"], "url": e["url"]}


async def make_plan(pid: str, reports: list[dict], baseline: dict | None = None, answers: dict | None = None,
                    use_graph: bool = True) -> dict:
    t0 = time.perf_counter()
    baseline, answers = baseline or {}, answers or {}
    found = rules.scan_reports(reports)
    graph_facts = {}
    if use_graph:
        try:
            graph_facts = await graph.patient_facts(pid)
        except Exception as e:  # the plan still works from the raw reports; say so
            graph_facts = {"error": str(e)[:200]}
        ent_text = _entity_text(graph_facts)
        if ent_text:
            extra = rules.scan(ent_text, "SelfGraph entities (HydraDB)").findings
            known = {(f.kind, f.id) for f in found.findings}
            found.findings += [f for f in extra if (f.kind, f.id) not in known]

    precautions = {}
    for f in found.findings:
        if f.kind == "precaution":
            precautions.setdefault(f.id, []).append({"report": f.report, "day": f.day, "quote": f.quote})
    if answers.get("shoulder_pain"):
        precautions.setdefault("prec:shoulder_pain", []).append({"report": "Patient answer", "quote": "Shoulder pain: yes"})
    if answers.get("dizzy"):
        precautions.setdefault("prec:fall_risk", []).append({"report": "Patient answer", "quote": "Dizziness: yes"})

    sites = {}
    for f in found.findings:
        if f.kind == "lesion":
            sites.setdefault(f.id, []).append({"report": f.report, "day": f.day, "quote": f.quote})

    hyp: dict[str, list[dict]] = {}
    for s, quotes in sites.items():
        for imp in kb.LESION_SITES[s][1]:
            hyp.setdefault(imp, []).append({"site": s, "site_name": kb.LESION_SITES[s][0],
                                            "side": kb.LESION_SITES[s][2], "quotes": quotes[:2]})
    # the camera can raise impairments no report mentions
    for imp in kb.IMPAIRMENTS:
        if imp not in hyp and _measure_status(imp, baseline)[0] in ("confirmed", "no_movement"):
            hyp[imp] = []
    if "imp:aphasia" in hyp:
        precautions.setdefault("prec:aphasia", []).append({"report": "Lesion site", "quote": "Left hemisphere lesion"})
    if "imp:neglect" in hyp:
        precautions.setdefault("prec:neglect", []).append({"report": "Lesion site", "quote": "Right parietal / right MCA lesion"})
    face_upper = _measure_status("imp:upper_face", baseline)
    if face_upper[0] == "confirmed":
        precautions.setdefault("prec:peripheral_face", []).append(
            {"report": "Camera", "quote": "Forehead or eye closure also weak on one side"})

    impairments = []
    for imp, why in hyp.items():
        status, seen = _measure_status(imp, baseline)
        impairments.append({"id": imp, "name": kb.IMPAIRMENTS[imp][0], "status": status, "camera": seen, "from_reports": why})

    t_graph = time.perf_counter()
    # impairments the camera cannot measure (aphasia) still get their practice, from the reports' lesion site
    has_ex = {t for x in kb.EXERCISES.values() for t in x["targets"]}
    paths = await graph.kb_paths([i["id"] for i in impairments if i["status"] != "not_confirmed"
                                  and (kb.IMPAIRMENTS[i["id"]][1] or i["id"] in has_ex)]) if use_graph else {}
    graph_ms = round(1000 * (time.perf_counter() - t_graph), 1)

    active = set(precautions)
    if "prec:peripheral_face" in active:  # pause all face work until a doctor checks the palsy type
        for p in paths.get("imp:lower_face", []):
            p["blocked_by"] = sorted(set(p["blocked_by"]) | {"prec:peripheral_face"})
    no_move = {i["id"] for i in impairments if i["status"] == "no_movement"}
    chosen, blocked = {}, {}
    for imp in impairments:
        for p in paths.get(imp["id"], []):
            ex = p["exercise"]
            hits = sorted(set(p["blocked_by"]) & active)
            if hits:
                blocked.setdefault(ex, {"exercise": ex, "name": kb.EXERCISES[ex]["name"], "because": hits,
                                        "because_names": [kb.PRECAUTIONS[h][0] for h in hits]})
                continue
            if ex not in WITHOUT_MOVEMENT and set(kb.EXERCISES[ex]["targets"]) & no_move:
                blocked.setdefault(ex, {"exercise": ex, "name": kb.EXERCISES[ex]["name"], "because": ["no_movement"],
                                        "because_names": [NO_MOVEMENT_REASON]})
                continue
            item = chosen.setdefault(ex, {"exercise": ex, **{k: kb.EXERCISES[ex][k] for k in
                                                              ("name", "plain", "region", "dose", "camera", "status")},
                                          "note": kb.EXERCISES[ex].get("note"), "paths": [], "rank": 9})
            studies = sorted((_study(e) for e in p["evidence"]), key=lambda s: STRENGTH_ORDER.get(s["strength"], 9))
            source = ([{"kind": "camera", **c} for c in imp["camera"]] or
                      [{"kind": "report", "site": w["site_name"], **w["quotes"][0]} for w in imp["from_reports"]][:1])
            item["paths"].append({"source": source, "impairment": imp["name"], "impairment_status": imp["status"],
                                  "studies": studies})
            rank = (0 if imp["status"] in ("confirmed", "no_movement") else 1 if imp["status"] == "borderline" else 2)
            item["rank"] = min(item["rank"], rank * 10 + STRENGTH_ORDER.get(studies[0]["strength"], 9))
    plan = sorted(chosen.values(), key=lambda x: (x["rank"], x["name"]))

    days = [r.get("day") or 0 for r in reports]
    # a stroke EVENT is dated by imaging or a discharge that reports it; later clinic notes only repeat the history
    stroke_days = [r.get("day") or 0 for r in reports if r.get("kind") in ("imaging", "discharge")
                   and re.search(r"infarct|stroke|tia\b", r["text"], re.I)]
    since = (max(days) - max(stroke_days)) if stroke_days else None
    stage = None if since is None else ("chronic" if since > CHRONIC_AFTER_DAYS else "subacute" if since > 7 else "acute")
    flags = [msg for pat, msg in DATA_FLAG_PATTERNS if any(re.search(pat, r["text"], re.I) for r in reports)]

    return {
        "patient": pid,
        "stage": stage, "days_since_last_stroke_report": since,
        "affected_side_hypothesis": sorted({w["side"] for i in impairments for w in i["from_reports"]}),
        "precautions": [{"id": p, "name": kb.PRECAUTIONS[p][0], "rule": kb.PRECAUTIONS[p][1], "sources": s[:3]}
                        for p, s in sorted(precautions.items())],
        "impairments": impairments,
        "plan": plan,
        "blocked": sorted(blocked.values(), key=lambda b: b["name"]),
        "data_flags": flags,
        "graph": {"patient_entities": len(graph_facts.get("entities", [])),
                  "patient_relations": len(graph_facts.get("relations", [])),
                  "kb_read_ms": graph_ms, "error": graph_facts.get("error")},
        "latency_ms": round(1000 * (time.perf_counter() - t0), 1),
        "disclaimer": "Draft for a therapist to review. Not a diagnosis, not medical advice, not clinically validated.",
    }


def plan_sync(*a, **kw) -> dict:
    return asyncio.run(make_plan(*a, **kw))
