"""Real sessions feed rehab retraining: incomplete rows are dropped, patients stay grouped, storage errors are loud."""
from __future__ import annotations

import pytest

import storage
import train_rehab_model as trm

GOOD = {
    "session_num": 3, "stroke_type": "Ischemic Stroke", "brain_region": "parietal", "affected_side": "left",
    "scan_confidence": 0.9, "lesion_coverage_pct": 10.0, "zones_affected": 2, "avg_severity": 0.5,
    "current_difficulty": "easy", "avg_match_pct": 0.6, "session_score": 20, "plan_id": "region_parietal_sensory",
    "next_difficulty": "medium", "avg_frustration": 0.2,
}


@pytest.fixture()
def store(tmp_path, monkeypatch):
    s = storage.JsonStore(tmp_path)
    monkeypatch.setattr(storage, "make_store", lambda: s)
    return s


def test_no_real_sessions_gives_an_empty_frame(store):
    assert trm.load_collected().empty


def test_complete_rows_are_kept_repeated_and_grouped_by_patient(store):
    store.add_rehab_log("asha-01", GOOD)
    real = trm.load_collected()
    assert len(real) == trm.REAL_ROW_REPEAT
    assert set(real["patient_id"]) == {"REAL_asha-01"}  # one group, so a patient never straddles train and test
    assert (real["recommended_plan"] == "region_parietal_sensory").all() and "plan_id" not in real


@pytest.mark.parametrize("missing", ["plan_id", "next_difficulty", "stroke_type", "avg_match_pct", "session_num"])
def test_rows_missing_an_input_or_label_are_dropped(store, missing):
    store.add_rehab_log("a", {**GOOD, missing: None})
    store.add_rehab_log("b", GOOD)
    real = trm.load_collected()
    assert set(real["patient_id"]) == {"REAL_b"}


def test_nan_values_are_dropped_not_trained_on(store):
    store.add_rehab_log("a", {**GOOD, "avg_match_pct": float("nan")})
    assert trm.load_collected().empty


def test_an_unreachable_database_stops_training_with_a_clear_message(monkeypatch):
    class Down(storage.JsonStore):
        def __init__(self):
            pass

        def export_rehab_logs(self, pid=None):
            raise storage.StoreUnavailable("no route")

        def close(self):
            pass

    monkeypatch.setattr(storage, "make_store", lambda: Down())
    with pytest.raises(SystemExit) as e:
        trm.load_collected()
    assert "Unset DATABASE_URL" in str(e.value)
