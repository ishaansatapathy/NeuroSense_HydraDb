"""
HTTP API tests. Every test gets a temporary JsonStore and scan folder, so real data is never touched, and the
classifier is replaced by a fixed result so these tests check the API, not the model.
"""
from __future__ import annotations

import io
import time
from pathlib import Path

import pytest

pytest.importorskip("httpx")
from fastapi.testclient import TestClient
from PIL import Image
from starlette.websockets import WebSocketDisconnect

import server
import storage

H_A = {"X-Patient-Id": "alice"}
H_B = {"X-Patient-Id": "bob"}


def fake_scan_result(_path: str) -> dict:
    return {
        "success": True, "predicted_class": "Ischemic Stroke", "confidence": 0.91, "all_predictions": {},
        "classification": {"prediction": "Ischemic", "confidence": 0.91, "top_predictions": []},
        "brain_region": {"region": "parietal"},
        "stroke_analysis": {"stroke_type": "Ischemic", "affected_zones": []},
    }


@pytest.fixture()
def api(tmp_path, monkeypatch):
    monkeypatch.setattr(server, "store", storage.JsonStore(tmp_path / "data"))
    monkeypatch.setattr(server, "SCANS_DIR", tmp_path / "images")
    (tmp_path / "images").mkdir()
    monkeypatch.setattr(server, "BASE_DIR", tmp_path)
    monkeypatch.setattr(server, "_classify_scan", fake_scan_result)
    return TestClient(server.app)


def png_bytes() -> bytes:
    buf = io.BytesIO()
    Image.new("L", (64, 64), 0).save(buf, "PNG")
    return buf.getvalue()


def upload(api, headers=None, name="scan.png", data=None):
    return api.post("/api/scan/upload", files={"file": (name, data or png_bytes(), "image/png")}, headers=headers or {})


def start(api, headers=H_A, **kw):
    body = {"exercises": ["fist", "pinch"], "difficulty": "easy", "affected_hand": "left", **kw}
    return api.post("/api/session/start", json=body, headers=headers)


# ---- next-session move suggestions ------------------------------------------------------------------
def test_next_moves_save_load_and_clear(api):
    assert api.get("/api/patient/next-moves", headers=H_A).json() == {"next_moves": None}
    body = {"suggestions": [{"finger": "ring", "moves": ["number_three", "number_four"]}]}
    saved = api.put("/api/patient/next-moves", json=body, headers=H_A).json()["next_moves"]
    assert saved["suggestions"] == body["suggestions"]
    assert api.get("/api/patient/next-moves", headers=H_A).json()["next_moves"]["suggestions"] == body["suggestions"]
    assert api.get("/api/patient/next-moves", headers=H_B).json() == {"next_moves": None}  # per patient
    assert api.put("/api/patient/next-moves", json={"suggestions": []}, headers=H_A).json() == {"next_moves": None}
    assert api.get("/api/patient/next-moves", headers=H_A).json() == {"next_moves": None}


@pytest.mark.parametrize("bad", [
    {"suggestions": [{"finger": "elbow", "moves": ["fist"]}]},                 # not a finger
    {"suggestions": [{"finger": "ring", "moves": ["not_a_pose"]}]},            # not a library pose
    {"suggestions": [{"finger": "ring", "moves": []}]},                        # nothing to suggest
    {"suggestions": [{"finger": "ring", "moves": ["fist"]}] * 6},              # too many
])
def test_next_moves_reject_bad_input(api, bad):
    assert api.put("/api/patient/next-moves", json=bad, headers=H_A).status_code == 422


# ---- carry-over between sessions ------------------------------------------------------------------
def test_progress_state_save_load_and_clear(api):
    url = "/api/patient/progress-state"
    assert api.get(url, headers=H_A).json() == {"progress_state": None}
    body = {
        "pose_levels": {"pinch": 2}, "pose_streaks": {"fist": 2},
        "next_difficulty": "easy", "reasons": ["High strain last time."],
    }
    saved = api.put(url, json=body, headers=H_A).json()["progress_state"]
    assert {k: saved[k] for k in body} == body
    assert api.get(url, headers=H_B).json() == {"progress_state": None}  # per patient
    assert api.put(url, json={}, headers=H_A).json() == {"progress_state": None}
    assert api.get(url, headers=H_A).json() == {"progress_state": None}


def test_progress_state_carries_arm_exercises(api):
    body = {"pose_levels": {"arm_raise": 1, "wrist_circle": 2}, "pose_streaks": {"elbow_flex": 3}}
    saved = api.put("/api/patient/progress-state", json=body, headers=H_A).json()["progress_state"]
    assert saved["pose_levels"] == body["pose_levels"] and saved["pose_streaks"] == body["pose_streaks"]


@pytest.mark.parametrize("bad", [
    {"pose_levels": {"not_a_pose": 1}},
    {"pose_levels": {"pinch": 3}},                 # only levels 1 and 2 carry
    {"pose_levels": {"pinch": 0}},
    {"next_difficulty": "extreme"},
    {"reasons": ["x" * 241]},
    {"reasons": ["x"] * 7},
    {"pose_streaks": {"fist": 0}},
    {"pose_streaks": {"not_a_pose": 2}},
])
def test_progress_state_rejects_bad_input(api, bad):
    assert api.put("/api/patient/progress-state", json=bad, headers=H_A).status_code == 422


def test_recommend_accepts_recent_matches_and_rejects_bad_ones(api):
    body = {"stroke_type": "Ischemic", "current_difficulty": "medium", "recent_match_pcts": [0.8, 0.8, 0.8]}
    assert api.post("/api/rehab/recommend", json=body, headers=H_A).status_code == 200
    body["recent_match_pcts"] = [1.5]
    assert api.post("/api/rehab/recommend", json=body, headers=H_A).status_code == 422


# ---- patient identity -----------------------------------------------------------------------------
@pytest.mark.parametrize("bad", ["a b", "../x", "x" * 65, "a/b", "a;b"])
def test_invalid_patient_header_is_a_400(api, bad):
    assert api.get("/api/scans", headers={"X-Patient-Id": bad}).status_code == 400


def test_missing_header_means_the_default_patient(api):
    sid = start(api, headers={}).json()["session_id"]
    assert api.get(f"/api/session/{sid}").status_code == 200
    assert api.get(f"/api/session/{sid}", headers={"X-Patient-Id": "default"}).status_code == 200


def test_patients_cannot_see_each_others_data(api):
    scan = upload(api, H_A).json()
    sid = start(api, H_A).json()["session_id"]
    api.post(f"/api/session/{sid}/update", json={"match_pct": 0.5}, headers=H_A)
    api.post(f"/api/session/{sid}/end", headers=H_A)

    assert api.get(f"/api/scan/{scan['scan_id']}", headers=H_B).status_code == 404
    assert api.get("/api/scans", headers=H_B).json() == []
    assert api.get("/api/scan/latest-analysis", headers=H_B).json() == {"has_scan": False}
    assert api.get(f"/api/session/{sid}", headers=H_B).status_code == 404
    assert api.post(f"/api/session/{sid}/update", json={}, headers=H_B).status_code == 404
    assert api.post(f"/api/session/{sid}/end", headers=H_B).status_code == 404
    assert api.get("/api/sessions", headers=H_B).json() == []
    assert api.get("/api/rehab/progress", headers=H_B).json()["total_sessions"] == 0
    assert api.get("/api/rehab/progress", headers=H_A).json()["total_sessions"] == 1


def test_patient_profiles_are_separate_and_validated(api):
    assert api.post("/api/patient", json={"name": "Asha", "age": 61}, headers=H_A).status_code == 200
    assert api.get("/api/patient", headers=H_A).json()["name"] == "Asha"
    assert api.get("/api/patient", headers=H_B).json()["name"] == ""
    assert api.post("/api/patient", json={"age": 500}, headers=H_A).status_code == 422
    assert api.post("/api/patient", json={"age": -1}, headers=H_A).status_code == 422


# ---- scans ----------------------------------------------------------------------------------------
def test_latest_analysis_is_not_shadowed_by_the_scan_id_route(api):
    paths = [r.path for r in server.app.routes if hasattr(r, "path")]
    assert paths.index("/api/scan/latest-analysis") < paths.index("/api/scan/{scan_id}")
    assert api.get("/api/scan/latest-analysis", headers=H_A).json() == {"has_scan": False}
    scan = upload(api, H_A).json()
    latest = api.get("/api/scan/latest-analysis", headers=H_A).json()
    assert latest["has_scan"] is True and latest["scan_id"] == scan["scan_id"]
    assert latest["stroke_analysis"]["stroke_type"] == "Ischemic"


def test_upload_returns_a_relative_path_and_stores_the_record(api, tmp_path):
    scan = upload(api, H_A).json()
    assert not scan["path"].startswith(("/", "C:", "c:")) and scan["path"].endswith(".png")
    assert (tmp_path / scan["path"]).exists()
    assert api.get(f"/api/scan/{scan['scan_id']}", headers=H_A).json()["filename"] == "scan.png"
    assert len(api.get("/api/scans", headers=H_A).json()) == 1


@pytest.mark.parametrize("name", ["evil.json", "x.exe", "noext", "a.PNG.json", ""])
def test_user_supplied_extensions_cannot_collide_with_scan_records(api, tmp_path, name):
    scan = upload(api, H_A, name=name or "unnamed").json()
    assert scan["path"].endswith((".jpg", ".png")) and not scan["path"].endswith(".json")
    assert not list((tmp_path / "images").glob("*.json"))


def test_oversized_uploads_are_refused_and_leave_nothing_behind(api, tmp_path, monkeypatch):
    monkeypatch.setattr(server, "MAX_UPLOAD_BYTES", 1000)
    r = upload(api, H_A, data=b"x" * 5000)
    assert r.status_code == 413
    assert not list((tmp_path / "images").iterdir())


def test_a_failed_save_does_not_leave_an_orphan_image(api, tmp_path, monkeypatch):
    def boom(*_a, **_k):
        raise storage.StoreUnavailable("down")

    monkeypatch.setattr(server.store, "save_scan", boom)
    assert upload(api, H_A).status_code == 503
    assert not list((tmp_path / "images").iterdir())


def test_scan_ids_with_path_tricks_are_not_found(api):
    for bad in ("..%5Cx", "%2e%2e", "a;b"):
        assert api.get(f"/api/scan/{bad}", headers=H_A).status_code == 404


# ---- sessions -------------------------------------------------------------------------------------
def test_session_lifecycle_and_dashboard_fields(api):
    sid = start(api).json()["session_id"]
    for m in (0.4, 0.8):
        assert api.post(f"/api/session/{sid}/update", json={"score": 1, "gesture": "fist", "match_pct": m, "frustration": 0.2}, headers=H_A).json() == {"status": "updated"}
    ended = api.post(f"/api/session/{sid}/end", headers=H_A).json()
    assert ended["status"] == "completed" and ended["avg_match"] == pytest.approx(60.0)

    row = api.get("/api/sessions", headers=H_A).json()[0]
    assert row["id"] == sid and row["date"] == ended["started_at"]
    assert row["exercises"] == ["fist", "pinch"] and row["difficulty"] == "easy" and row["affected_hand"] == "left"
    assert isinstance(row["duration_minutes"], (int, float)) and row["avg_match"] == pytest.approx(60.0)


def test_dashboard_fields_default_sensibly_for_a_session_with_no_events(api):
    start(api)
    row = api.get("/api/sessions", headers=H_A).json()[0]
    assert row["avg_match"] == 0.0 and row["duration_minutes"] == 0 and row["exercises"]


def test_ending_twice_is_harmless_and_late_updates_are_kept(api):
    sid = start(api).json()["session_id"]
    first = api.post(f"/api/session/{sid}/end", headers=H_A).json()
    assert api.post(f"/api/session/{sid}/end", headers=H_A).json()["ended_at"] == first["ended_at"]
    assert api.post(f"/api/session/{sid}/update", json={"match_pct": 0.5}, headers=H_A).status_code == 200
    assert len(api.get(f"/api/session/{sid}", headers=H_A).json()["timeline"]) == 1


@pytest.mark.parametrize("payload", [
    {"frustration": 1.5}, {"frustration": -0.1}, {"match_pct": 1.5}, {"match_pct": -1}, {"confidence": 2},
    {"score": -1}, {"score": 10**9}, {"gesture": "x" * 41},
])
def test_session_updates_are_validated(api, payload):
    sid = start(api).json()["session_id"]
    assert api.post(f"/api/session/{sid}/update", json=payload, headers=H_A).status_code == 422


@pytest.mark.parametrize("body", [
    {"difficulty": "extreme"}, {"affected_hand": "both"}, {"duration_minutes": 0}, {"duration_minutes": 999},
    {"exercises": ["x"] * 61}, {"exercises": ["y" * 41]},
])
def test_session_start_is_validated(api, body):
    assert start(api, **body).status_code == 422


def test_unknown_sessions_are_404(api):
    assert api.get("/api/session/nope", headers=H_A).status_code == 404
    assert api.post("/api/session/nope/update", json={}, headers=H_A).status_code == 404
    assert api.post("/api/session/nope/end", headers=H_A).status_code == 404


# ---- rehab ----------------------------------------------------------------------------------------
def test_recommend_validates_frustration_and_eases_difficulty(api):
    assert api.post("/api/rehab/recommend", json={"avg_frustration": 1.5}).status_code == 422
    assert api.post("/api/rehab/recommend", json={"avg_frustration": -0.1}).status_code == 422
    body = {"stroke_type": "Ischemic Stroke", "brain_region": "parietal", "current_difficulty": "medium",
            "session_num": 6, "avg_match_pct": 0.8, "avg_frustration": 0.9}
    out = api.post("/api/rehab/recommend", json=body).json()
    assert out["recommended_difficulty"] == "easy" and any("strain" in line for line in out["reasoning"])


def test_progress_reports_average_frustration(api):
    sid = start(api, difficulty="medium").json()["session_id"]
    for m, f in ((0.5, 0.2), (0.7, 0.6)):
        api.post(f"/api/session/{sid}/update", json={"match_pct": m, "frustration": f}, headers=H_A)
    api.post(f"/api/session/{sid}/end", headers=H_A)
    p = api.get("/api/rehab/progress", headers=H_A).json()["history"][0]
    assert p["avg_frustration"] == pytest.approx(0.4) and p["avg_match_pct"] == pytest.approx(60.0)
    assert p["difficulty"] == "medium"


def test_rehab_log_is_stored_per_patient_and_ignores_a_body_patient_id(api):
    r = api.post("/api/rehab/log", json={"patient_id": "bob", "session_num": 2, "plan_id": "p", "avg_frustration": 0.3}, headers=H_A)
    assert r.status_code == 200 and r.json()["storage"] == "json"
    assert [row["patient_id"] for row in server.store.export_rehab_logs()] == ["alice"]


# ---- availability ---------------------------------------------------------------------------------
class DownStore(storage.JsonStore):
    def _down(self, *a, **k):
        raise storage.StoreUnavailable("host ep-secret.neon.tech refused")

    get_patient = list_scans = latest_scan = list_sessions = session_summaries = ping = _down


def test_database_outage_is_a_503_that_leaks_nothing(api, tmp_path, monkeypatch):
    monkeypatch.setattr(server, "store", DownStore(tmp_path / "down"))
    r = api.get("/api/scans", headers=H_A)
    assert r.status_code == 503 and "neon" not in r.text and "ep-secret" not in r.text
    assert api.get("/api/rehab/progress", headers=H_A).status_code == 503
    assert api.get("/api/sessions", headers=H_A).status_code == 503


def test_health_reports_storage_and_degrades_on_outage(api, tmp_path, monkeypatch):
    start(api)
    ok = api.get("/api/health").json()
    assert ok["status"] == "ok" and ok["storage"] == "json" and ok["storage_ok"] is True and ok["sessions_count"] == 1
    monkeypatch.setattr(server, "store", DownStore(tmp_path / "down"))
    bad = api.get("/api/health").json()
    assert bad["status"] == "degraded" and bad["storage_ok"] is False


# ---- websocket ------------------------------------------------------------------------------------
def test_websocket_stores_events_for_the_owner(api):
    sid = start(api, H_A).json()["session_id"]
    with api.websocket_connect(f"/ws/session/{sid}?patient_id=alice") as ws:
        ws.send_json({"score": 4, "match_pct": 0.5, "note": "hello"})
        ws.send_json(["not", "a", "dict"])  # ignored, must not kill the connection
        ws.send_json({"score": 5})
        for _ in range(100):  # the test client cancels the server task on disconnect, so wait for the saves first
            if len(server.store.get_session(sid, "alice")["timeline"]) == 2:
                break
            time.sleep(0.05)
    session = api.get(f"/api/session/{sid}", headers=H_A).json()
    assert session["score"] == 5 and len(session["timeline"]) == 2
    assert session["timeline"][0]["note"] == "hello"


def test_websocket_refuses_other_patients_and_unknown_sessions(api):
    sid = start(api, H_A).json()["session_id"]
    for url in (f"/ws/session/{sid}?patient_id=bob", "/ws/session/nope?patient_id=alice", f"/ws/session/{sid}?patient_id=../x"):
        with pytest.raises(WebSocketDisconnect):
            with api.websocket_connect(url):
                pass


def test_server_and_website_list_the_same_exercises():
    import re

    import gesture_constants

    ts = (Path(__file__).resolve().parents[1] / "website" / "src" / "config" / "gestures.ts").read_text(encoding="utf-8")
    assert re.findall(r"\{ id: '([a-z_]+)'", ts) == list(gesture_constants.EXERCISE_IDS)


# ---- healthy-hand reference -----------------------------------------------------------------------
def test_hand_reference_save_load_and_clear(api):
    url = "/api/hand/reference"
    assert api.get(url, headers=H_A).json() == {"hand_reference": None}
    body = {"healthy_hand": "left", "poses": {"fist": [0.7, 0.9, 0.9, 0.85, 0.8]}}
    saved = api.put(url, json=body, headers=H_A).json()["hand_reference"]
    assert saved["poses"] == body["poses"] and saved["healthy_hand"] == "left"
    assert api.get(url, headers=H_B).json() == {"hand_reference": None}  # per patient
    assert api.put(url, json={"healthy_hand": "left", "poses": {}}, headers=H_A).json() == {"hand_reference": None}


@pytest.mark.parametrize("bad", [
    {"poses": {"fist": [0.5] * 5}},                                   # which hand is missing
    {"healthy_hand": "both", "poses": {}},
    {"healthy_hand": "left", "poses": {"fist": [0.5] * 4}},           # five fingers
    {"healthy_hand": "left", "poses": {"fist": [1.5, 0, 0, 0, 0]}},   # bend is 0..1
    {"healthy_hand": "left", "poses": {"arm_raise": [0.5] * 5}},      # hand poses only
])
def test_hand_reference_rejects_bad_input(api, bad):
    assert api.put("/api/hand/reference", json=bad, headers=H_A).status_code == 422
