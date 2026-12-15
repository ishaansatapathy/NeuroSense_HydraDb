"""JSON-to-PostgreSQL migration: dry run writes nothing, apply preserves data, re-running changes nothing."""
from __future__ import annotations

import importlib.util
import json
import os
import re
import uuid
from pathlib import Path

import pytest

import settings
import storage
from storage import JsonStore, PgStore

HAVE_DB = bool(settings.get("DATABASE_URL")) and os.environ.get("SKIP_DB_TESTS") != "1"
pytestmark = pytest.mark.skipif(not HAVE_DB, reason="DATABASE_URL not set")

spec = importlib.util.spec_from_file_location("migrate_script", Path(__file__).resolve().parents[1] / "scripts" / "migrate_json_to_postgres.py")
script = importlib.util.module_from_spec(spec)
spec.loader.exec_module(script)


@pytest.fixture(scope="module")
def pg():
    name = f"test_{uuid.uuid4().hex[:12]}"
    s = PgStore(schema=name)
    s.migrate()
    yield s
    assert re.fullmatch(r"test_[0-9a-f]{12}", name)
    s.close()
    import psycopg

    with psycopg.connect(settings.database_url(), autocommit=True) as conn:
        conn.execute(f'DROP SCHEMA IF EXISTS "{name}" CASCADE')


@pytest.fixture()
def legacy(tmp_path, pg):
    with pg._conn() as conn:
        conn.execute(f'TRUNCATE "{pg.schema}".patients CASCADE')
    d = tmp_path / "data"
    for sub in ("scans", "sessions", "rehab_training"):
        (d / sub).mkdir(parents=True)
    (d / "patient_profile.json").write_text(json.dumps({"name": "Legacy", "age": 70}))
    (d / "scans" / "abc12345.json").write_text(json.dumps({
        "scan_id": "abc12345", "filename": "a.png", "path": "data/scans/abc12345.png", "uploaded_at": "2026-04-17T11:00:00",
        "predicted_class": "Normal", "confidence": 0.8, "stroke_analysis": {"stroke_type": "None"}}))
    (d / "scans" / "broken.json").write_text("{nope")
    (d / "sessions" / "sess0001.json").write_text(json.dumps({
        "session_id": "sess0001", "status": "completed", "started_at": "2026-04-17T11:42:26.267247",
        "ended_at": "2026-04-17T11:42:44.459014", "config": {"difficulty": "easy", "exercises": ["fist"]}, "score": 2,
        "exercises_completed": 2, "total_exercises": 3, "duration_seconds": 18, "avg_match": 55.0, "peak_match": 70.0,
        "timeline": [{"time": "2026-04-17T11:42:30", "gesture": "fist", "match_pct": 0.4, "confidence": 0.9, "score": 1, "old_key": "kept"},
                     {"time": "2026-04-17T11:42:40", "gesture": "fist", "match_pct": 0.7, "score": 2}]}))
    (d / "sessions" / "sess0002.json").write_text(json.dumps({
        "session_id": "sess0002", "patient_id": "someone-else", "status": "active", "started_at": "2026-04-18T10:00:00",
        "config": {}, "timeline": []}))
    (d / "sessions" / "bad id.json").write_text(json.dumps({"session_id": "../bad", "started_at": "2026-04-18T10:00:00"}))
    (d / "rehab_training" / "collected_sessions.csv").write_text(
        "patient_id,session_num,stroke_type,avg_match_pct,plan_id,avg_frustration,logged_at\n"
        "default,2,Ischemic Stroke,0.61,p1,0.2,2026-04-17T12:00:00\n"
        "default,3,Ischemic Stroke,nan,p2,,2026-04-17T12:05:00\n"
        "other,1,Normal,0.5,p3,0.1,2026-04-17T12:10:00\n")
    return d


def test_dry_run_reports_but_writes_nothing(legacy, pg):
    r = script.migrate(legacy, pg, apply=False)
    assert r["scans_new"] == 1 and r["sessions_new"] == 1 and r["events_new"] == 2 and r["rehab_logs_new"] == 2
    assert r["skipped_unreadable"] == 2 and r["skipped_other_patient"] == 2  # broken scan + bad session id; foreign session + csv row
    assert pg.stats() == {"patients": 0, "scans": 0, "sessions": 0}


def test_apply_copies_everything_and_keeps_the_data(legacy, pg):
    script.migrate(legacy, pg, apply=True)
    assert pg.get_patient("default")["name"] == "Legacy"
    scan = pg.get_scan("abc12345", "default")
    assert scan["predicted_class"] == "Normal" and scan["stroke_analysis"] == {"stroke_type": "None"}
    s = pg.get_session("sess0001", "default")
    assert s["status"] == "completed" and s["score"] == 2 and s["avg_match"] == 55.0 and s["duration_seconds"] == 18
    assert [e["match_pct"] for e in s["timeline"]] == [0.4, 0.7] and s["timeline"][0]["old_key"] == "kept"
    assert pg.get_session("sess0002", "default") is None
    logs = pg.export_rehab_logs("default")
    assert [l["session_num"] for l in logs] == [2, 3] and logs[1]["avg_match_pct"] is None  # 'nan' text becomes null


def test_rerunning_changes_nothing(legacy, pg):
    script.migrate(legacy, pg, apply=True)
    before = pg.stats(), pg.export_rehab_logs("default")
    again = script.migrate(legacy, pg, apply=True)
    assert again["scans_new"] == again["sessions_new"] == again["events_new"] == again["rehab_logs_new"] == 0
    assert again["scans_existing"] == 1 and again["sessions_existing"] == 1 and again["rehab_logs_existing"] == 2
    assert (pg.stats(), pg.export_rehab_logs("default")) == before


def test_an_existing_profile_is_never_overwritten(legacy, pg):
    pg.save_patient("default", {"name": "Edited in the app"})
    script.migrate(legacy, pg, apply=True)
    assert pg.get_patient("default")["name"] == "Edited in the app"


def test_migrating_into_a_named_patient(legacy, pg):
    legacy_session = json.loads((legacy / "sessions" / "sess0001.json").read_text())
    legacy_session.update(session_id="named001", patient_id="asha-01")
    (legacy / "sessions" / "named001.json").write_text(json.dumps(legacy_session))
    r = script.migrate(legacy, pg, patient="asha-01", apply=True)
    assert r["sessions_new"] == 1
    assert pg.get_session("named001", "asha-01") is not None and pg.get_session("named001", "default") is None


def test_the_data_survives_a_round_trip_through_the_file_store_format(legacy, pg):
    """Whatever the file store would have returned for the session, the database returns the same timeline."""
    script.migrate(legacy, pg, apply=True)
    from_files = JsonStore(legacy).get_session("sess0001", "default")
    from_db = pg.get_session("sess0001", "default")
    keys = ("gesture", "match_pct", "confidence", "score", "old_key")
    assert [{k: e[k] for k in keys if k in e} for e in from_files["timeline"]] == [{k: e[k] for k in keys if k in e} for e in from_db["timeline"]]
