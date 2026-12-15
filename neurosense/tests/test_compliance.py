"""
Consent, data export and deletion, the audit trail, and the production start-up check. Runs with login enforced and
the consent requirement on, exactly as a real server does.
"""
from __future__ import annotations

import io
import json

import pytest

pytest.importorskip("httpx")
from fastapi.testclient import TestClient
from PIL import Image

import auth
import consent
import server
import settings
import storage

pytestmark = [pytest.mark.auth, pytest.mark.consent]
PW = "correct horse battery"


@pytest.fixture()
def store(tmp_path, monkeypatch):
    s = storage.JsonStore(tmp_path / "data")
    monkeypatch.setattr(server, "store", s)
    monkeypatch.setattr(server, "SCANS_DIR", tmp_path / "images")
    monkeypatch.setattr(server, "BASE_DIR", tmp_path)
    (tmp_path / "images").mkdir()
    monkeypatch.setattr(server, "_classify_scan", lambda _p: {"predicted_class": "Normal", "confidence": 0.9})
    return s


@pytest.fixture()
def people(store):
    admin = auth.create_account(store, "admin@x.org", PW, "admin", "Admin")
    t1 = auth.create_account(store, "t1@x.org", PW, "therapist", "T One")
    for pid in ("p1", "p2"):
        store.save_patient(pid, {"name": pid.upper()})
        store.set_patient_therapist(pid, t1["id"])
        auth.create_account(store, f"{pid}@x.org", PW, "patient", pid.upper(), pid)
    return {"admin": admin, "t1": t1}


def client_for(email: str) -> TestClient:
    c = TestClient(server.app)
    assert c.post("/api/auth/login", json={"email": email, "password": PW}).status_code == 200
    return c


def png() -> bytes:
    buf = io.BytesIO()
    Image.new("L", (32, 32), 0).save(buf, "PNG")
    return buf.getvalue()


def agree(c: TestClient, headers: dict | None = None):
    r = c.post("/api/patient/consent", json={"version": consent.CONSENT_VERSION, "accept": True}, headers=headers or {})
    assert r.status_code == 200, r.text
    return r.json()


# ---- consent --------------------------------------------------------------------------------------------------------
def test_health_data_needs_consent_first(people):
    c = client_for("p1@x.org")
    r = c.post("/api/scan/upload", files={"file": ("s.png", png(), "image/png")})
    assert r.status_code == 403 and r.json()["detail"] == "consent_required"
    assert c.post("/api/session/start", json={"exercises": ["fist"]}).status_code == 403
    assert c.put("/api/patient/progress-state", json={"next_difficulty": "easy"}).status_code == 403
    assert c.post("/api/assistant/ask", json={"question": "How often should I exercise?"}).status_code == 403
    # reading your own record and the consent screen itself never need it
    assert c.get("/api/patient").status_code == 200
    assert c.get("/api/patient/consent").json()["current"] is False

    agree(c)
    assert c.post("/api/scan/upload", files={"file": ("s.png", png(), "image/png")}).status_code == 200
    assert c.post("/api/session/start", json={"exercises": ["fist"]}).status_code == 200


def test_consent_shows_the_text_and_records_who_and_how(people):
    c = client_for("p1@x.org")
    info = c.get("/api/patient/consent").json()
    assert info["text"]["version"] == consent.CONSENT_VERSION and len(info["text"]["points"]) >= 4
    rec = agree(c)["consent"]
    assert rec["version"] == consent.CONSENT_VERSION and rec["method"] == "self" and rec["recorder_role"] == "patient"


def test_staff_can_record_consent_given_in_clinic(people):
    t = client_for("t1@x.org")
    rec = agree(t, {"X-Patient-Id": "p2"})["consent"]
    assert rec["method"] == "recorded_by_staff" and rec["recorder_role"] == "therapist"
    assert client_for("p2@x.org").get("/api/patient/consent").json()["current"] is True


def test_an_old_version_cannot_be_accepted_and_withdrawal_stops_processing(people):
    c = client_for("p1@x.org")
    assert c.post("/api/patient/consent", json={"version": "1999-old", "accept": True}).status_code == 409
    agree(c)
    assert c.post("/api/patient/consent", json={"version": consent.CONSENT_VERSION, "accept": False}).json()["current"] is False
    assert c.post("/api/session/start", json={"exercises": ["fist"]}).status_code == 403


def test_a_new_consent_version_asks_again(people, monkeypatch):
    c = client_for("p1@x.org")
    agree(c)
    monkeypatch.setattr(consent, "CONSENT_VERSION", "2099-v9")
    assert c.get("/api/patient/consent").json()["current"] is False
    assert c.post("/api/session/start", json={"exercises": ["fist"]}).status_code == 403


# ---- export and deletion -------------------------------------------------------------------------------------------
def test_export_contains_everything_about_the_patient_and_nothing_else(people):
    c = client_for("p1@x.org")
    agree(c)
    c.post("/api/scan/upload", files={"file": ("s.png", png(), "image/png")})
    c.put("/api/hand/reference", json={"healthy_hand": "left", "poses": {"fist": [0.7, 0.9, 0.9, 0.9, 0.9]}})
    p2 = client_for("p2@x.org")
    agree(p2)
    p2.post("/api/scan/upload", files={"file": ("other.png", png(), "image/png")})

    r = c.get("/api/patient/export")
    assert r.status_code == 200 and "attachment" in r.headers["content-disposition"]
    data = json.loads(r.content)
    assert data["patient_id"] == "p1" and data["profile"]["name"] == "P1"
    assert [s["filename"] for s in data["scans"]] == ["s.png"]
    assert data["hand_reference"]["poses"]["fist"] == [0.7, 0.9, 0.9, 0.9, 0.9]
    assert data["consent"]["version"] == consent.CONSENT_VERSION
    assert any(e["action"] == "POST /api/scan/upload" for e in data["access_log"])


def test_delete_removes_records_images_and_the_patients_login(people, store, tmp_path):
    c = client_for("p1@x.org")
    agree(c)
    c.post("/api/scan/upload", files={"file": ("s.png", png(), "image/png")})
    sid = c.post("/api/session/start", json={"exercises": ["fist"]}).json()["session_id"]
    c.post(f"/api/session/{sid}/end")
    c.post("/api/rehab/log", json={"session_num": 1})
    c.put("/api/patient/progress-state", json={"next_difficulty": "easy"})
    assert list((tmp_path / "images").iterdir())

    assert c.post("/api/patient/delete", json={"confirm": "yes"}).status_code == 400  # must be typed out
    r = c.post("/api/patient/delete", json={"confirm": "delete my data"})
    assert r.status_code == 200
    d = r.json()["deleted"]
    assert d["scans"] == 1 and d["sessions"] == 1 and d["rehab_logs"] == 1 and d["accounts"] == 1 and d["image_files"] == 1
    assert not list((tmp_path / "images").iterdir())

    assert store.list_scans("p1") == [] and store.list_sessions("p1") == [] and store.export_rehab_logs("p1") == []
    assert store.get_progress_state("p1") is None and store.get_consent("p1") is None
    assert store.get_user_by_email("p1@x.org") is None
    assert c.get("/api/auth/me").status_code == 401  # logged out: the account is gone
    # the other patient is untouched, and the deletion itself is on record
    assert store.get_user_by_email("p2@x.org") is not None
    assert any(e["action"] == "POST /api/patient/delete" and e["status"] == 200 for e in store.list_audit("p1"))


def test_a_therapist_cannot_delete_or_export_a_patient_they_do_not_have(people, store):
    other = auth.create_account(store, "t2@x.org", PW, "therapist", "T Two")
    store.save_patient("p3", {"name": "P3"})
    store.set_patient_therapist("p3", other["id"])
    t = client_for("t1@x.org")
    assert t.post("/api/patient/delete", json={"confirm": "DELETE MY DATA"}, headers={"X-Patient-Id": "p3"}).status_code == 403
    assert t.get("/api/patient/export", headers={"X-Patient-Id": "p3"}).status_code == 403
    assert store.get_patient("p3")["name"] == "P3"


# ---- audit trail ---------------------------------------------------------------------------------------------------
def test_changes_logins_and_bulk_reads_are_audited_but_plain_reads_are_not(people, store):
    c = client_for("p1@x.org")
    agree(c)
    c.get("/api/patient")                      # plain read: not recorded
    c.get("/api/patient/export")               # bulk read: recorded
    TestClient(server.app).post("/api/auth/login", json={"email": "p1@x.org", "password": "wrong password!"})
    actions = [(e["action"], e["status"]) for e in store.list_audit()]
    assert ("POST /api/auth/login", 200) in actions and ("POST /api/auth/login", 401) in actions
    assert ("POST /api/patient/consent", 200) in actions and ("GET /api/patient/export", 200) in actions
    assert not any(a == "GET /api/patient" for a, _ in actions)
    mine = store.list_audit("p1")
    assert all(e["patient_id"] == "p1" for e in mine) and mine[0]["actor_role"] == "patient"


def test_refused_requests_are_audited_too(people, store):
    client_for("p1@x.org").post("/api/session/start", json={"exercises": ["fist"]})
    assert ("POST /api/session/start", 403) in [(e["action"], e["status"]) for e in store.list_audit("p1")]


def test_who_can_read_the_audit_trail(people):
    agree(client_for("p1@x.org"))
    assert client_for("admin@x.org").get("/api/admin/audit").json()["entries"]
    assert client_for("t1@x.org").get("/api/admin/audit").status_code == 403
    log = client_for("p1@x.org").get("/api/patient/access-log").json()["entries"]
    assert log and set(log[0]) == {"at", "actor_role", "action", "status"}  # no staff ids for patients


def test_the_audit_never_records_request_bodies(people, store):
    c = client_for("p1@x.org")
    agree(c)
    c.put("/api/hand/reference", json={"healthy_hand": "left", "poses": {"fist": [0.123, 0.9, 0.9, 0.9, 0.9]}})
    assert "0.123" not in json.dumps(store.list_audit())
    assert "correct horse" not in json.dumps(store.list_audit())


# ---- production start-up check ----------------------------------------------------------------------------------------
SAFE = {"AUTH_MODE": "required", "ALLOW_GUEST_LOGIN": "0", "COOKIE_SECURE": "1", "REQUIRE_CONSENT": "1"}


def test_a_safe_production_configuration_passes():
    assert settings.production_problems(SAFE) == []


@pytest.mark.parametrize("change, words", [
    ({"AUTH_MODE": "off"}, "AUTH_MODE"),
    ({"ALLOW_GUEST_LOGIN": "1"}, "ALLOW_GUEST_LOGIN"),
    ({"ALLOW_GUEST_LOGIN": ""}, "ALLOW_GUEST_LOGIN"),   # unset means on
    ({"COOKIE_SECURE": ""}, "COOKIE_SECURE"),
    ({"REQUIRE_CONSENT": "0"}, "REQUIRE_CONSENT"),
    ({"ALLOW_VOICE_GENERATE": "1"}, "ALLOW_VOICE_GENERATE"),
])
def test_each_unsafe_setting_is_named(change, words):
    problems = settings.production_problems({**SAFE, **change})
    assert len(problems) == 1 and words in problems[0]


def test_the_server_refuses_to_start_in_production_with_unsafe_settings():
    import os
    import subprocess
    import sys

    env = {**os.environ, "APP_ENV": "production", "ALLOW_GUEST_LOGIN": "1", "COOKIE_SECURE": "1",
           "AUTH_MODE": "required", "REQUIRE_CONSENT": "1", "RAG_WARMUP": "0"}
    r = subprocess.run([sys.executable, "-c", "import server"], cwd=settings.BASE_DIR, env=env,
                       capture_output=True, text=True, timeout=120)
    assert r.returncode != 0 and "ALLOW_GUEST_LOGIN" in (r.stderr + r.stdout)


# ---- honest labels on heuristic scan figures -----------------------------------------------------------------------
@pytest.mark.parametrize("prediction", ["Hemorrhagic", "Ischemic"])
def test_typical_regions_say_they_are_not_located_on_the_scan(prediction):
    from ml.brain_region_rules import build_brain_region_for_prediction

    r = build_brain_region_for_prediction(prediction, 0.9, "unused.png")
    assert r["located_on_scan"] is False and r["method"] == "typical_for_stroke_type"


def test_the_report_names_the_region_as_typical_not_found():
    text = (settings.BASE_DIR / "report_pdf.py").read_text(encoding="utf-8")
    assert "not located on the scan" in text
