"""Clinic dashboard: alert rules, ordering, and who sees which patients (plan task 30)."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

import clinic

NOW = datetime(2026, 11, 2, 12, 0, tzinfo=timezone.utc)


def summary(days_ago: float, match: float, strain: float = 0.1) -> dict:
    return {"session_id": f"s{days_ago}", "started_at": (NOW - timedelta(days=days_ago)).isoformat(), "avg_match": match,
            "avg_frustration": strain, "score": 10, "exercises_completed": 3, "difficulty": "easy"}


def scan(uncertain: bool = False, label: str = "Ischemic Stroke") -> dict:
    return {"scan_id": "sc1", "predicted_class": label, "uploaded_at": NOW.isoformat(),
            "classification": {"uncertain": uncertain, "p_stroke": 0.7}}


def codes(row: dict) -> list[str]:
    return [a["code"] for a in row["alerts"]]


@pytest.mark.parametrize("values, expected", [
    ([], "not_enough_data"), ([50], "not_enough_data"),
    ([50, 49], "stable"), ([50, 52.9], "stable"), ([50, 46], "declining"), ([50, 60], "improving"),
    ([10, 90, 90, 90, 90, 60], "declining"),  # only the last five count: 90 -> 60
])
def test_trend(values, expected):
    assert clinic.trend(values) == expected


def test_a_patient_doing_well_has_no_alerts():
    data = {"latest_scan": scan(), "summaries": [summary(5, 0.5), summary(3, 0.55), summary(1, 0.6)]}
    row = clinic.patient_row({"id": "p1", "name": "Asha"}, data, NOW)
    assert row["alerts"] == [] and row["trend"] == "improving" and row["sessions"] == 3
    assert row["recent_match_pct"] == 55.0 and row["days_since_session"] == 1


def test_each_rule_fires():
    data = {"latest_scan": scan(uncertain=True),
            "summaries": [summary(20, 0.7), summary(15, 0.6, strain=0.6), summary(10, 0.5)]}
    row = clinic.patient_row({"id": "p1"}, data, NOW)
    assert codes(row) == ["scan_review", "high_strain", "declining", "inactive"]  # most severe first
    assert "60%" in row["alerts"][1]["text"] and "10 days" in row["alerts"][3]["text"]


def test_strain_only_counts_recent_sessions():
    data = {"latest_scan": scan(), "summaries": [summary(9, 0.5, strain=0.9)] + [summary(d, 0.5) for d in (3, 2, 1)]}
    assert "high_strain" not in codes(clinic.patient_row({"id": "p"}, data, NOW))


def test_strain_threshold_matches_the_safety_rule():
    from rehab_recommender import apply_frustration  # noqa: F401  (the rule the threshold mirrors)

    at = {"latest_scan": scan(), "summaries": [summary(1, 0.5, strain=clinic.HIGH_STRAIN)]}
    below = {"latest_scan": scan(), "summaries": [summary(1, 0.5, strain=clinic.HIGH_STRAIN - 0.01)]}
    assert "high_strain" in codes(clinic.patient_row({"id": "p"}, at, NOW))
    assert "high_strain" not in codes(clinic.patient_row({"id": "p"}, below, NOW))


def test_new_patients_get_onboarding_hints():
    assert codes(clinic.patient_row({"id": "p"}, {}, NOW)) == ["no_scan"]
    assert codes(clinic.patient_row({"id": "p"}, {"latest_scan": scan(), "summaries": []}, NOW)) == ["no_sessions"]


def test_naive_local_timestamps_from_the_file_store_are_understood():
    local_now = NOW.astimezone().replace(tzinfo=None)  # what datetime.now().isoformat() writes
    data = {"latest_scan": scan(), "summaries": [{**summary(0, 0.5), "started_at": (local_now - timedelta(days=8)).isoformat()}]}
    row = clinic.patient_row({"id": "p"}, data, NOW)
    assert row["days_since_session"] == 8 and "inactive" in codes(row)


def test_overview_orders_by_need_and_counts():
    patients = [{"id": "ok", "name": "Zed"}, {"id": "new", "name": "Amy"}, {"id": "urgent", "name": "Bob"}]
    data = {"ok": {"latest_scan": scan(), "summaries": [summary(1, 0.5)]},
            "urgent": {"latest_scan": scan(uncertain=True), "summaries": [summary(1, 0.5, strain=0.8)]}}
    ov = clinic.build_overview(patients, data, NOW, {"t1": "Dr T"})
    assert [r["id"] for r in ov["patients"]] == ["urgent", "new", "ok"]
    assert ov["totals"] == {"patients": 3, "active_last_7_days": 2, "needing_attention": 1, "sessions": 2}
    assert ov["alert_counts"] == {"scan_review": 1, "high_strain": 1, "no_scan": 1}


# ---- endpoint ----------------------------------------------------------------------------------------
pytest.importorskip("httpx")


@pytest.fixture()
def people(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    import auth
    import server
    import storage

    s = storage.JsonStore(tmp_path / "data")
    monkeypatch.setattr(server, "store", s)
    pw = "correct horse battery"
    auth.create_account(s, "admin@x.org", pw, "admin")
    t1 = auth.create_account(s, "t1@x.org", pw, "therapist", "Dr One")
    t2 = auth.create_account(s, "t2@x.org", pw, "therapist", "Dr Two")
    for pid, t in (("p1", t1), ("p2", t2)):
        s.save_patient(pid, {"name": pid.upper()})
        s.set_patient_therapist(pid, t["id"])
    auth.create_account(s, "p1@x.org", pw, "patient", "P1", "p1")
    sid = s.create_session("p1", {"exercises": ["fist"], "difficulty": "easy"}, 3)["session_id"]
    s.add_event(sid, "p1", {"score": 1, "gesture": "fist", "match_pct": 0.4, "frustration": 0.7})
    s.end_session(sid, "p1")

    def login(email):
        c = TestClient(server.app)
        assert c.post("/api/auth/login", json={"email": email, "password": pw}).status_code == 200
        return c
    return login


@pytest.mark.auth
def test_therapists_see_only_their_patients(people):
    ov = people("t1@x.org").get("/api/clinic/overview").json()
    assert [r["id"] for r in ov["patients"]] == ["p1"]
    row = ov["patients"][0]
    assert row["therapist_name"] == "Dr One" and row["sessions"] == 1 and "high_strain" in codes(row)


@pytest.mark.auth
def test_overview_carries_each_patients_suggested_moves(people):
    import server

    server.store.save_next_moves("p1", [{"finger": "ring", "moves": ["number_three"]}])
    rows = {r["id"]: r for r in people("admin@x.org").get("/api/clinic/overview").json()["patients"]}
    assert rows["p1"]["next_moves"]["suggestions"] == [{"finger": "ring", "moves": ["number_three"]}]
    assert rows["p2"]["next_moves"] is None


@pytest.mark.auth
def test_admins_see_everyone_with_therapist_names(people):
    ov = people("admin@x.org").get("/api/clinic/overview").json()
    assert {r["id"]: r["therapist_name"] for r in ov["patients"]} == {"p1": "Dr One", "p2": "Dr Two"}


@pytest.mark.auth
def test_patients_and_strangers_are_refused(people):
    assert people("p1@x.org").get("/api/clinic/overview").status_code == 403
    from fastapi.testclient import TestClient

    import server
    assert TestClient(server.app).get("/api/clinic/overview").status_code == 401
