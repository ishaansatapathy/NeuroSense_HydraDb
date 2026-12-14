"""Offline tests: rules and planner without HydraDB (use_graph=False), plus the knowledge base's integrity."""
import json
from pathlib import Path

from rehab import kb, rules
from rehab.plan import plan_sync

DEMO = json.loads((Path(__file__).parents[1] / "rehab" / "demo" / "demo_patient.json").read_text(encoding="utf-8"))


def test_kb_references_resolve():
    for k, x in kb.EXERCISES.items():
        assert all(t in kb.IMPAIRMENTS for t in x["targets"]), k
        assert all(e in kb.EVIDENCE for e in x["evidence"]), k
        assert all(p in kb.PRECAUTIONS for p in x["blocked_by"]), k
        assert x["evidence"], f"{k} has no evidence"
    for _name, imps, side in kb.LESION_SITES.values():
        assert side in ("left", "right") and all(i in kb.IMPAIRMENTS for i in imps)


def test_no_overhead_shoulder_exercise():
    for x in kb.EXERCISES.values():
        if x["region"] == "shoulder":
            assert "shoulder height" in x["plain"] and "prec:shoulder_pain" in x["blocked_by"]


def test_anticoagulant_and_rhythm_are_found_with_quotes():
    r = rules.scan("Started on apixaban 5 mg. ECG: atrial flutter with variable AV block.", "note", 3)
    ids = r.ids("precaution")
    assert {"prec:bleeding", "prec:cardiac_rhythm"} <= ids
    assert all(f.quote and f.report == "note" for f in r.findings)


def test_left_mca_means_right_side():
    r = rules.scan("Chronic infarct in the left frontoparietal lobes (left MCA territory).", "CT", 0)
    assert "site:left_mca" in r.ids("lesion")
    assert kb.LESION_SITES["site:left_mca"][2] == "right"


def test_demo_plan_blocks_shoulder_and_keeps_reasons():
    p = plan_sync("demo", DEMO["reports"], {"m:finger_ext": {"ratio": 0.6, "side": "left", "quality": 0.9}},
                  use_graph=False)
    assert p["stage"] == "subacute" and p["affected_side_hypothesis"] == ["left"]
    prec = {x["id"] for x in p["precautions"]}
    assert {"prec:shoulder_pain", "prec:bleeding", "prec:cardiac_rhythm", "prec:befast", "prec:neglect"} <= prec
    status = {i["id"]: i["status"] for i in p["impairments"]}
    assert status["imp:hand_opening"] == "confirmed"


def test_no_movement_is_its_own_status():
    p = plan_sync("demo", DEMO["reports"], {"m:finger_ext": {"ratio": 0.05, "side": "left", "quality": 0.9}},
                  use_graph=False)
    assert {i["id"]: i["status"] for i in p["impairments"]}["imp:hand_opening"] == "no_movement"


def test_without_movement_only_mirror_practice_stays():
    from rehab.plan import WITHOUT_MOVEMENT

    for ex in WITHOUT_MOVEMENT:
        assert "mirror" in kb.EXERCISES[ex]["name"].lower() and kb.EXERCISES[ex]["evidence"]


def test_peripheral_face_pauses_face_work():
    base = {"m:smile_excursion": {"ratio": 0.5, "side": "left"}, "m:brow_raise": {"ratio": 0.4, "side": "left"}}
    p = plan_sync("demo", DEMO["reports"], base, use_graph=False)
    assert "prec:peripheral_face" in {x["id"] for x in p["precautions"]}


def test_chronic_stage_ignores_history_mentions():
    reps = [{"name": "MRI", "day": 0, "kind": "imaging", "text": "Acute infarct, left MCA territory."},
            {"name": "Clinic", "day": 400, "kind": "clinic", "text": "History of repeated stroke. On warfarin."}]
    p = plan_sync("x", reps, use_graph=False)
    assert p["stage"] == "chronic" and p["days_since_last_stroke_report"] == 400
