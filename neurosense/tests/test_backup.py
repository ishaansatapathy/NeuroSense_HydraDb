"""
Backup and restore round trips: everything a patient has comes back the same, login sessions do not, and a restore
never overwrites a store that already holds patients unless forced. PostgreSQL runs in throw-away schemas.
"""
from __future__ import annotations

import os
import re
import uuid
import zipfile

import pytest

import auth
import settings
import storage
from scripts import backup

HAVE_DB = bool(settings.get("DATABASE_URL")) and os.environ.get("SKIP_DB_TESTS") != "1"
PW = "correct horse battery"


def populate(store: storage.Store, images_dir) -> None:
    images_dir.mkdir(parents=True, exist_ok=True)
    (images_dir / "scan1.png").write_bytes(b"\x89PNG fake image bytes")
    t = auth.create_account(store, "t1@x.org", PW, "therapist", "T One")
    store.save_patient("p1", {"name": "Asha", "age": 61})
    store.set_patient_therapist("p1", t["id"])
    auth.create_account(store, "p1@x.org", PW, "patient", "Asha", "p1")
    auth.login(store, "p1@x.org", PW)  # creates a login session, which must not survive a restore
    store.save_scan("p1", {"scan_id": "scan1", "filename": "a.png", "path": "data/scans/scan1.png",
                           "uploaded_at": "2026-11-01T10:00:00", "predicted_class": "Ischemic", "confidence": 0.9})
    sid = store.create_session("p1", {"exercises": ["fist"], "difficulty": "easy", "affected_hand": "left"}, 1)["session_id"]
    store.add_event(sid, "p1", {"gesture": "fist", "match_pct": 0.7, "score": 1})
    store.end_session(sid, "p1")
    store.add_rehab_log("p1", {"session_num": 1, "plan_id": "ischemic_motor"})
    store.save_progress_state("p1", {"pose_levels": {"fist": 1}, "next_difficulty": "medium", "reasons": ["Held."]})
    store.save_hand_reference("p1", {"healthy_hand": "left", "poses": {"fist": [0.7, 0.9, 0.9, 0.9, 0.9]}})
    store.save_consent("p1", {"version": "2026-11-v1", "accepted_at": "2026-11-01T09:00:00+00:00", "recorded_by": "u",
                              "recorder_role": "patient", "method": "self"})
    store.add_audit({"actor_id": "u", "actor_role": "patient", "action": "POST /api/scan/upload", "patient_id": "p1",
                     "status": 200, "detail": {"request_id": "abc"}})


def comparable(store: storage.Store) -> dict:
    data = store.export_patient("p1")
    data.pop("exported_at")
    for s in data["sessions"]:
        s.pop("timeline", None)  # event timestamps are compared through the summary fields instead
    return data


# ---- files ----------------------------------------------------------------------------------------------------------
def test_file_store_round_trip(tmp_path):
    src = storage.JsonStore(tmp_path / "a")
    populate(src, tmp_path / "a" / "scans")
    zpath = backup.backup_json(tmp_path / "a", tmp_path / "a" / "scans", tmp_path / "backups")
    names = zipfile.ZipFile(zpath).namelist()
    assert "manifest.json" in names and "images/scan1.png" in names
    assert "data/auth/sessions.json" not in names  # logins are never backed up

    out = backup.restore_json(zpath, tmp_path / "b", tmp_path / "b" / "scans")
    assert out["images"] == 1
    dst = storage.JsonStore(tmp_path / "b")
    assert comparable(dst) == comparable(src)
    assert (tmp_path / "b" / "scans" / "scan1.png").read_bytes() == b"\x89PNG fake image bytes"
    assert dst.get_user_by_email("p1@x.org") is not None and dst.patient_therapist("p1")


def test_file_restore_refuses_a_store_with_patients(tmp_path):
    src = storage.JsonStore(tmp_path / "a")
    populate(src, tmp_path / "a" / "scans")
    zpath = backup.backup_json(tmp_path / "a", tmp_path / "a" / "scans", tmp_path / "backups")
    with pytest.raises(SystemExit):
        backup.restore_json(zpath, tmp_path / "a", tmp_path / "a" / "scans")


# ---- PostgreSQL -----------------------------------------------------------------------------------------------------
@pytest.fixture()
def two_schemas():
    if not HAVE_DB:
        pytest.skip("DATABASE_URL not set")
    names = [f"test_{uuid.uuid4().hex[:12]}" for _ in range(2)]
    stores = [storage.PgStore(schema=n) for n in names]
    for s in stores:
        s.migrate()
    yield stores
    import psycopg

    for s, n in zip(stores, names):
        s.close()
        assert re.fullmatch(r"test_[0-9a-f]{12}", n)  # never drop anything else
        with psycopg.connect(settings.database_url(), autocommit=True) as conn:
            conn.execute(f'DROP SCHEMA IF EXISTS "{n}" CASCADE')


def test_postgres_round_trip(two_schemas, tmp_path):
    src, dst = two_schemas
    populate(src, tmp_path / "img_a")
    zpath = backup.backup_pg(src, tmp_path / "img_a", tmp_path / "backups")
    z = zipfile.ZipFile(zpath)
    assert "tables/auth_sessions.csv" not in z.namelist()

    out = backup.restore_pg(zpath, dst, tmp_path / "img_b")
    assert out["patients"] == 1 and out["users"] == 2 and out["images"] == 1
    assert comparable(dst) == comparable(src)
    assert dst.patient_therapist("p1") == src.patient_therapist("p1")
    # nobody is logged in after a restore, and new rows still get fresh ids
    with dst._conn() as conn:
        assert conn.execute(f'SELECT count(*) AS n FROM "{dst.schema}".auth_sessions').fetchone()["n"] == 0
    dst.add_audit({"action": "POST /after-restore", "patient_id": "p1", "status": 200})
    assert dst.list_audit("p1")[0]["action"] == "POST /after-restore"


def test_postgres_restore_refuses_a_database_with_patients(two_schemas, tmp_path):
    src, dst = two_schemas
    populate(src, tmp_path / "img_a")
    zpath = backup.backup_pg(src, tmp_path / "img_a", tmp_path / "backups")
    dst.save_patient("someone", {"name": "Already here"})
    with pytest.raises(SystemExit):
        backup.restore_pg(zpath, dst, tmp_path / "img_b")
    assert dst.get_patient("someone")["name"] == "Already here"  # nothing was changed
