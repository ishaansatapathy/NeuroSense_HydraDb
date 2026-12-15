"""
Store contract tests. Every test runs against JsonStore (a temp folder) and, when DATABASE_URL is set, against
PgStore on Neon inside a throw-away schema that is dropped afterwards, so real data is never touched.
Set SKIP_DB_TESTS=1 to run only the file store.
"""
from __future__ import annotations

import json
import math
import os
import re
import threading
import uuid

import pytest

import settings
import storage
from storage import JsonStore, PgStore, StoreUnavailable

HAVE_DB = bool(settings.get("DATABASE_URL")) and os.environ.get("SKIP_DB_TESTS") != "1"
A, B = "alice", "bob"


@pytest.fixture(scope="module")
def pg_store():
    """One store (so one connection pool and one migration) in a throw-away schema, dropped afterwards."""
    if not HAVE_DB:
        pytest.skip("DATABASE_URL not set")
    name = f"test_{uuid.uuid4().hex[:12]}"
    s = PgStore(schema=name)
    s.migrate()
    yield s
    assert re.fullmatch(r"test_[0-9a-f]{12}", name)  # never drop anything else
    s.close()
    import psycopg

    with psycopg.connect(settings.database_url(), autocommit=True) as conn:
        conn.execute(f'DROP SCHEMA IF EXISTS "{name}" CASCADE')


@pytest.fixture(params=["json", "pg"])
def store(request, tmp_path):
    if request.param == "json":
        yield JsonStore(tmp_path)
        return
    s = request.getfixturevalue("pg_store")
    with s._conn() as conn:  # each test starts clean
        conn.execute(f'TRUNCATE "{s.schema}".patients CASCADE')
    yield s


def kinds(store) -> str:
    return store.kind


# ---- patients -------------------------------------------------------------------------------------
def test_patient_defaults_and_roundtrip(store):
    assert store.get_patient(A) == storage.PROFILE_DEFAULTS
    saved = store.save_patient(A, {"name": "Asha", "age": 61, "affected_side": "left", "bogus": "ignored"})
    assert saved["name"] == "Asha" and "bogus" not in saved
    assert store.get_patient(A)["age"] == 61 and store.get_patient(A)["affected_side"] == "left"


def test_patients_are_isolated_and_listed(store):
    store.save_patient(A, {"name": "Asha"})
    store.save_patient(B, {"name": "Bala"})
    assert store.get_patient(A)["name"] == "Asha" and store.get_patient(B)["name"] == "Bala"
    assert {A, B} <= set(store.list_patients())


@pytest.mark.parametrize("bad", ["", "a b", "../x", "x" * 65, "a/b", "a\\b", "näme"])
def test_invalid_patient_ids_are_refused(store, bad):
    with pytest.raises(ValueError):
        store.get_patient(bad)
    with pytest.raises(ValueError):
        store.save_patient(bad, {})


# ---- scans ----------------------------------------------------------------------------------------
def _scan(sid: str, cls: str = "Normal", conf: float = 0.9, at: str = "2026-01-01T10:00:00") -> dict:
    return {"scan_id": sid, "filename": f"{sid}.png", "path": f"data/scans/{sid}.png", "uploaded_at": at,
            "predicted_class": cls, "confidence": conf, "stroke_analysis": {"stroke_type": cls}}


def test_scan_roundtrip_and_isolation(store):
    store.save_scan(A, _scan("s1"))
    got = store.get_scan("s1", A)
    assert got["predicted_class"] == "Normal" and got["stroke_analysis"] == {"stroke_type": "Normal"}
    assert store.get_scan("s1", B) is None
    assert store.list_scans(B) == []


def test_scans_come_back_newest_first_with_a_limit(store):
    for i in range(4):
        store.save_scan(A, _scan(f"s{i}", at=f"2026-01-0{i + 1}T10:00:00"))
    ids = [s["scan_id"] for s in store.list_scans(A)]
    assert ids[0] == "s3"
    assert len(store.list_scans(A, limit=2)) == 2
    assert store.latest_scan(A)["scan_id"] == "s3"
    assert store.latest_scan(B) is None


def test_scan_with_nan_does_not_crash(store):
    store.save_scan(A, {**_scan("nan1"), "confidence": float("nan"), "all_predictions": {"x": float("inf")}})
    assert store.get_scan("nan1", A) is not None


@pytest.mark.parametrize("bad", ["../etc/passwd", "..\\x", "a/b", "", "x" * 65, "s1;drop table scans"])
def test_scan_ids_that_could_escape_are_rejected(store, bad):
    assert store.get_scan(bad, A) is None


def test_scan_ids_are_validated_on_write(store):
    with pytest.raises(ValueError):
        store.save_scan(A, _scan("../evil"))


# ---- sessions -------------------------------------------------------------------------------------
def _new(store, pid=A, difficulty="easy"):
    return store.create_session(pid, {"exercises": ["fist"], "difficulty": difficulty, "affected_hand": "left"}, 3)


def test_create_and_get_session(store):
    s = _new(store)
    assert s["status"] == "active" and s["timeline"] == [] and s["score"] == 0
    got = store.get_session(s["session_id"], A)
    assert got["config"]["difficulty"] == "easy" and got["total_exercises"] == 3
    assert store.get_session(s["session_id"], B) is None
    assert store.get_session("nope", A) is None and store.get_session("../x", A) is None


def test_events_keep_typed_fields_and_extras(store):
    sid = _new(store)["session_id"]
    assert store.add_event(sid, A, {"gesture": "fist", "match_pct": 0.5, "frustration": 0.2, "score": 3, "custom": {"k": 1}}) is True
    out = store.get_session(sid, A)
    e = out["timeline"][0]
    assert (e["gesture"], e["match_pct"], e["frustration"], e["score"], e["custom"]) == ("fist", 0.5, 0.2, 3, {"k": 1})
    assert "time" in e and out["score"] == 3
    assert store.add_event("missing", A, {}) is False
    assert store.add_event(sid, B, {"score": 1}) is False  # another patient's session


def test_hostile_event_values_are_neutralised(store):
    sid = _new(store)["session_id"]
    store.add_event(sid, A, {"match_pct": "high", "frustration": float("nan"), "score": True, "gesture": 5, "confidence": math.inf})
    out = store.get_session(sid, A)
    e = out["timeline"][0]
    assert not {"match_pct", "frustration", "gesture", "confidence"} & set(e) and out["score"] == 0


def test_oversized_extras_are_dropped(store):
    sid = _new(store)["session_id"]
    store.add_event(sid, A, {"blob": "x" * 10_000})
    entry = store.get_session(sid, A)["timeline"][0]
    assert "blob" not in entry and "_dropped" in entry


def test_ending_a_session_computes_the_summary(store):
    sid = _new(store)["session_id"]
    for m in (0.4, 0.6, 0.8):
        store.add_event(sid, A, {"match_pct": m, "score": 1})
    ended = store.end_session(sid, A)
    assert ended["status"] == "completed" and ended["ended_at"] and ended["duration_seconds"] >= 0
    assert ended["exercises_completed"] == 3
    assert ended["avg_match"] == pytest.approx(60.0) and ended["peak_match"] == pytest.approx(80.0)


def test_ending_twice_changes_nothing(store):
    sid = _new(store)["session_id"]
    first = store.end_session(sid, A)
    second = store.end_session(sid, A)
    assert first["ended_at"] == second["ended_at"] and second["status"] == "completed"
    assert store.end_session("missing", A) is None and store.end_session(sid, B) is None


def test_a_late_event_updates_a_finished_session(store):
    sid = _new(store)["session_id"]
    store.add_event(sid, A, {"match_pct": 0.2})
    store.end_session(sid, A)
    store.add_event(sid, A, {"match_pct": 0.8})
    late = store.get_session(sid, A)
    assert late["exercises_completed"] == 2 and late["avg_match"] == pytest.approx(50.0) and late["peak_match"] == pytest.approx(80.0)


def test_sessions_list_newest_first_scoped_and_limited(store):
    ids = []
    for _ in range(3):
        ids.append(_new(store)["session_id"])
    _new(store, pid=B)
    mine = store.list_sessions(A)
    assert {s["session_id"] for s in mine} == set(ids)
    assert [s["started_at"] for s in mine] == sorted((s["started_at"] for s in mine), reverse=True)
    assert len(store.list_sessions(A, limit=2)) == 2 and len(store.list_sessions(B)) == 1


def test_concurrent_events_are_all_kept(store):
    sid = _new(store)["session_id"]
    errors: list[Exception] = []

    def worker(n: int) -> None:
        try:
            for i in range(4):
                store.add_event(sid, A, {"match_pct": 0.5, "gesture": f"g{n}-{i}"})
        except Exception as e:  # pragma: no cover - reported below
            errors.append(e)

    threads = [threading.Thread(target=worker, args=(n,)) for n in range(8)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert not errors
    assert len(store.get_session(sid, A)["timeline"]) == 32


# ---- summaries ------------------------------------------------------------------------------------
def test_session_summaries_only_cover_finished_sessions_with_events(store):
    done = _new(store, difficulty="medium")["session_id"]
    store.add_event(done, A, {"match_pct": 0.5, "frustration": 0.2, "score": 2})
    store.add_event(done, A, {"match_pct": 0.7, "frustration": 0.6, "score": 3})
    store.end_session(done, A)
    store.end_session(_new(store)["session_id"], A)          # finished, no events
    active = _new(store)["session_id"]
    store.add_event(active, A, {"match_pct": 0.9})           # still active
    legacy = _new(store)["session_id"]
    store.add_event(legacy, A, {"match_pct": 0.4})           # no frustration recorded
    store.end_session(legacy, A)
    _new(store, pid=B)

    out = {s["session_id"]: s for s in store.session_summaries(A)}
    assert set(out) == {done, legacy}
    assert out[done]["avg_match"] == pytest.approx(0.6) and out[done]["avg_frustration"] == pytest.approx(0.4)
    assert out[done]["difficulty"] == "medium" and out[done]["score"] == 3
    assert out[legacy]["avg_frustration"] == 0.0
    assert store.session_summaries(B) == []


# ---- rehab logs -----------------------------------------------------------------------------------
def test_rehab_logs_are_stored_and_filtered(store):
    store.add_rehab_log(A, {"session_num": 2, "stroke_type": "Ischemic Stroke", "avg_match_pct": 0.61, "plan_id": "p", "avg_frustration": 0.2, "ignored": 1})
    store.add_rehab_log(B, {"session_num": 1, "avg_match_pct": float("nan")})
    mine = store.export_rehab_logs(A)
    assert len(mine) == 1 and mine[0]["patient_id"] == A and mine[0]["plan_id"] == "p"
    assert float(mine[0]["avg_match_pct"]) == pytest.approx(0.61) and int(mine[0]["session_num"]) == 2
    everything = store.export_rehab_logs()
    assert {r["patient_id"] for r in everything} == {A, B}
    nan_row = [r for r in everything if r["patient_id"] == B][0]
    assert nan_row["avg_match_pct"] in (None, "")


def test_ping_and_stats(store):
    store.ping()
    _new(store)
    assert store.stats()["sessions"] == 1


# ---- file store only ------------------------------------------------------------------------------
def test_json_store_reads_legacy_files(tmp_path):
    s = JsonStore(tmp_path)
    (tmp_path / "sessions" / "old1.json").write_text(json.dumps({
        "session_id": "old1", "status": "completed", "started_at": "2026-01-01T09:00:00", "ended_at": None,
        "config": {}, "score": 0, "exercises_completed": 0, "total_exercises": 0, "timeline": [], "duration_seconds": 0}))
    (tmp_path / "patient_profile.json").write_text(json.dumps({"name": "Legacy", "age": 70}))
    assert s.get_session("old1", "default")["session_id"] == "old1"      # no patient_id means 'default'
    assert s.get_session("old1", A) is None
    assert s.get_patient("default")["name"] == "Legacy" and "default" in s.list_patients()


def test_json_store_skips_corrupt_files(tmp_path):
    s = JsonStore(tmp_path)
    s.create_session(A, {}, 1)
    (tmp_path / "sessions" / "broken.json").write_text("{not json")
    (tmp_path / "scans" / "broken.json").write_text("")
    assert len(s.list_sessions(A)) == 1 and s.list_scans(A) == []


def test_json_store_readers_never_see_a_half_written_file(tmp_path):
    """Regression: a read racing a write used to hit truncated JSON (seen as a flaky test and as random 500s)."""
    s = JsonStore(tmp_path)
    sid = s.create_session(A, {}, 1)["session_id"]
    errors: list[Exception] = []
    done = threading.Event()

    def writer() -> None:
        try:
            for i in range(150):
                s.add_event(sid, A, {"match_pct": 0.5, "note": "x" * 200, "i": i})
        except Exception as e:  # pragma: no cover
            errors.append(e)
        finally:
            done.set()

    def reader() -> None:
        try:
            while not done.is_set():
                assert s.get_session(sid, A) is not None
                s.list_sessions(A)
        except Exception as e:  # pragma: no cover
            errors.append(e)

    threads = [threading.Thread(target=writer)] + [threading.Thread(target=reader) for _ in range(3)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert not errors, errors[:1]
    assert len(s.get_session(sid, A)["timeline"]) == 150
    assert not list((tmp_path / "sessions").glob("*.tmp"))  # temporary files are always swapped in


def test_json_store_appends_to_an_existing_log_with_an_older_header(tmp_path):
    s = JsonStore(tmp_path)
    s.log_path.write_text("patient_id,session_num,logged_at\ndefault,1,2026-01-01T00:00:00\n")
    s.add_rehab_log("default", {"session_num": 2, "plan_id": "dropped: header has no such column"})
    rows = s.export_rehab_logs()
    assert [r["session_num"] for r in rows] == ["1", "2"]


# ---- next-session move suggestions ------------------------------------------------------------------
MOVES = [{"finger": "ring", "moves": ["number_three", "number_four"]}]


def test_next_moves_roundtrip_replace_and_clear(store):
    assert store.get_next_moves(A) is None
    saved = store.save_next_moves(A, MOVES)
    assert saved["suggestions"] == MOVES and saved["at"]
    assert store.get_next_moves(A)["suggestions"] == MOVES
    other = [{"finger": "pinky", "moves": ["shaka"]}]
    store.save_next_moves(A, other)
    assert store.get_next_moves(A)["suggestions"] == other  # replaced, not appended
    assert store.save_next_moves(A, []) is None and store.get_next_moves(A) is None


def test_next_moves_are_per_patient_and_batched(store):
    store.save_next_moves(A, MOVES)
    assert store.get_next_moves(B) is None
    assert set(store.next_moves_for([A, B, "nobody"])) == {A}
    assert store.next_moves_for([]) == {}


def test_next_moves_do_not_touch_the_profile(store):
    store.save_patient(A, {"name": "Asha"})
    store.save_next_moves(A, MOVES)
    assert store.get_patient(A)["name"] == "Asha" and set(store.get_patient(A)) == set(storage.PROFILE_DEFAULTS)
    assert store.list_patients().count(A) == 1


def test_next_moves_reject_unsafe_ids(store):
    with pytest.raises(ValueError):
        store.save_next_moves("../x", MOVES)


# ---- carry-over between sessions ------------------------------------------------------------------
STATE = {
    "pose_levels": {"pinch": 2, "fist": 1}, "pose_streaks": {"point": 2},
    "next_difficulty": "medium", "reasons": ["Held steady."],
}


def test_progress_state_roundtrip_replace_and_clear(store):
    assert store.get_progress_state(A) is None
    saved = store.save_progress_state(A, STATE)
    assert {k: saved[k] for k in STATE} == STATE and saved["at"]
    assert {k: store.get_progress_state(A)[k] for k in STATE} == STATE
    store.save_progress_state(A, {"next_difficulty": "hard"})
    got = store.get_progress_state(A)
    assert got["pose_levels"] == {} and got["pose_streaks"] == {} and got["next_difficulty"] == "hard"  # replaced
    assert store.save_progress_state(A, {"pose_streaks": {"fist": 1}})["pose_streaks"] == {"fist": 1}  # streaks alone
    assert store.save_progress_state(A, {"pose_levels": {}, "next_difficulty": None, "reasons": ["x"]}) is None
    assert store.get_progress_state(A) is None


def test_progress_state_is_per_patient_and_leaves_the_rest_alone(store):
    store.save_patient(A, {"name": "Asha"})
    store.save_next_moves(A, MOVES)
    store.save_progress_state(A, STATE)
    assert store.get_progress_state(B) is None
    assert store.get_patient(A)["name"] == "Asha" and set(store.get_patient(A)) == set(storage.PROFILE_DEFAULTS)
    assert store.get_next_moves(A)["suggestions"] == MOVES


def test_progress_state_rejects_unsafe_ids(store):
    with pytest.raises(ValueError):
        store.save_progress_state("../x", STATE)


# ---- healthy-hand reference -----------------------------------------------------------------------
REF = {"healthy_hand": "left", "poses": {"fist": [0.7, 0.9, 0.9, 0.85, 0.8], "point": [0.6, 0.05, 0.9, 0.9, 0.9]}}


def test_hand_reference_roundtrip_replace_and_clear(store):
    assert store.get_hand_reference(A) is None
    saved = store.save_hand_reference(A, REF)
    assert saved["healthy_hand"] == "left" and saved["poses"] == REF["poses"] and saved["at"]
    store.save_hand_reference(A, {"healthy_hand": "right", "poses": {"pinch": [0.3, 0.5, 0.9, 0.9, 0.9]}})
    assert set(store.get_hand_reference(A)["poses"]) == {"pinch"}  # replaced, not merged
    assert store.save_hand_reference(A, {"healthy_hand": "right", "poses": {}}) is None
    assert store.get_hand_reference(A) is None


def test_hand_reference_is_per_patient_and_leaves_the_rest_alone(store):
    store.save_progress_state(A, STATE)
    store.save_hand_reference(A, REF)
    assert store.get_hand_reference(B) is None
    assert store.get_progress_state(A)["pose_levels"] == STATE["pose_levels"]


def test_hand_reference_rejects_unsafe_ids(store):
    with pytest.raises(ValueError):
        store.save_hand_reference("../x", REF)


# ---- database only --------------------------------------------------------------------------------
@pytest.mark.skipif(not HAVE_DB, reason="DATABASE_URL not set")
def test_migrations_are_idempotent(pg_store):
    assert pg_store.migrate() == []
    with pg_store._conn() as conn:
        versions = [r["version"] for r in conn.execute(f'SELECT version FROM "{pg_store.schema}".schema_migrations ORDER BY 1').fetchall()]
    on_disk = sorted(int(p.name.split("_", 1)[0]) for p in storage.MIGRATIONS_DIR.glob("*.sql"))
    assert versions == on_disk and on_disk[:3] == [1, 2, 3]


def test_unreachable_database_raises_store_unavailable():
    s = PgStore(url="postgresql://u:p@127.0.0.1:9/none", open_timeout=2, connect_timeout=1)
    with pytest.raises(StoreUnavailable):
        s.ping()


def test_unsafe_schema_names_are_refused():
    with pytest.raises(ValueError):
        PgStore(url="postgresql://u:p@h/db", schema='x"; DROP SCHEMA public; --')


# ---- accounts (plan task 29): both stores must enforce the same rules ----------------------------
def _user(email: str, role: str = "therapist", patient_id: str | None = None) -> dict:
    return {"id": uuid.uuid4().hex, "email": email, "password_hash": "scrypt$hash", "role": role,
            "display_name": email.split("@")[0], "patient_id": patient_id}


def test_users_roundtrip_without_leaking_hashes(store):
    made = store.create_user(_user("t@x.org"))
    assert made["email"] == "t@x.org" and "password_hash" not in made
    assert store.get_user_by_email("t@x.org")["password_hash"] == "scrypt$hash"  # only the login path sees it
    assert store.get_user_by_email("nobody@x.org") is None
    store.create_user(_user("a@x.org", "admin"))
    listed = store.list_users()
    assert [u["email"] for u in listed] == ["a@x.org", "t@x.org"] and all("password_hash" not in u for u in listed)


def test_emails_and_patient_logins_are_unique(store):
    store.create_user(_user("t@x.org"))
    with pytest.raises(storage.AccountExists):
        store.create_user(_user("t@x.org", "admin"))
    store.save_patient(A, {"name": "Alice"})
    store.create_user(_user("alice@x.org", "patient", A))
    with pytest.raises(storage.AccountExists):
        store.create_user(_user("alice2@x.org", "patient", A))  # one login per patient


def test_auth_sessions_resolve_until_they_expire_or_are_deleted(store):
    from datetime import datetime, timedelta, timezone

    uid = store.create_user(_user("t@x.org"))["id"]
    later = datetime.now(timezone.utc) + timedelta(hours=1)
    store.create_auth_session("h1", uid, later)
    store.create_auth_session("h2", uid, later)
    store.create_auth_session("old", uid, datetime.now(timezone.utc) - timedelta(seconds=1))
    assert store.resolve_auth_session("h1")["email"] == "t@x.org"
    assert store.resolve_auth_session("old") is None and store.resolve_auth_session("missing") is None
    store.delete_auth_session("h1")
    store.delete_auth_session("h1")  # deleting twice is harmless
    assert store.resolve_auth_session("h1") is None and store.resolve_auth_session("h2") is not None
    store.delete_user_sessions(uid)
    assert store.resolve_auth_session("h2") is None


def test_a_new_password_hash_is_stored(store):
    uid = store.create_user(_user("t@x.org"))["id"]
    store.set_password_hash(uid, "scrypt$new")
    assert store.get_user_by_email("t@x.org")["password_hash"] == "scrypt$new"


def test_patients_are_listed_per_therapist(store):
    t1 = store.create_user(_user("t1@x.org"))["id"]
    t2 = store.create_user(_user("t2@x.org"))["id"]
    store.save_patient(A, {"name": "Alice"})
    store.set_patient_therapist(A, t1)
    store.set_patient_therapist(B, t2)  # creates the patient if needed
    assert store.patient_exists(B) and not store.patient_exists("carol")
    assert store.patient_therapist(A) == t1 and store.patient_therapist("carol") is None
    assert [p["id"] for p in store.list_patients_for(t1)] == [A]
    assert store.list_patients_for(t1)[0]["name"] == "Alice"
    assert {p["id"] for p in store.list_patients_for(None)} >= {A, B}
    store.set_patient_therapist(A, None)
    assert store.list_patients_for(t1) == [] and store.patient_therapist(A) is None
    with pytest.raises(ValueError):
        store.set_patient_therapist("../x", t1)


def test_overview_batches_latest_scans_and_summaries(store):
    store.save_scan(A, _scan("old", at="2026-01-01T10:00:00"))
    store.save_scan(A, _scan("new", cls="Ischemic Stroke", at="2026-02-01T10:00:00"))
    sid = _new(store, A)["session_id"]
    store.add_event(sid, A, {"score": 1, "gesture": "fist", "match_pct": 0.5, "frustration": 0.2})
    store.end_session(sid, A)
    _new(store, A)  # unfinished: not summarised
    ov = store.overview([A, B, A])  # duplicates are harmless
    assert set(ov) == {A, B}
    assert ov[A]["latest_scan"]["scan_id"] == "new" and ov[A]["latest_scan"]["predicted_class"] == "Ischemic Stroke"
    assert [s["session_id"] for s in ov[A]["summaries"]] == [sid]
    assert ov[A]["summaries"][0]["avg_match"] == pytest.approx(0.5)
    assert ov[A]["summaries"] == store.session_summaries(A)  # same shape as the per-patient call
    assert ov[B] == {"latest_scan": None, "summaries": []}
    assert store.overview([]) == {}


# ---- consent, audit trail, export and deletion -----------------------------------------------------------------------
CONSENT = {"version": "2026-11-v1", "accepted_at": "2026-11-26T10:00:00+00:00", "recorded_by": "u1",
           "recorder_role": "patient", "method": "self"}


def test_consent_roundtrip_and_withdrawal(store):
    assert store.get_consent(A) is None
    assert store.save_consent(A, CONSENT) == CONSENT
    assert store.get_consent(A) == CONSENT and store.get_consent(B) is None
    assert store.save_consent(A, None) is None and store.get_consent(A) is None


def test_audit_is_newest_first_and_filters_by_patient(store):
    for i, pid in enumerate([A, B, A]):
        store.add_audit({"actor_id": f"u{i}", "actor_role": "patient", "action": f"POST /x{i}", "patient_id": pid,
                         "status": 200, "detail": {"n": i}})
    rows = store.list_audit(A)
    assert [r["action"] for r in rows] == ["POST /x2", "POST /x0"]
    assert rows[0]["detail"] == {"n": 2} and rows[0]["at"]
    assert len(store.list_audit()) == 3 and len(store.list_audit(limit=1)) == 1


def test_delete_patient_data_removes_everything_about_one_patient_only(store):
    import auth

    for pid in (A, B):
        store.save_patient(pid, {"name": pid})
        store.save_scan(pid, _scan(f"scan_{pid}"))
        sid = _new(store, pid)["session_id"]
        store.add_event(sid, pid, {"gesture": "fist", "match_pct": 0.5})
        store.end_session(sid, pid)
        store.add_rehab_log(pid, {"session_num": 1})
        store.save_next_moves(pid, MOVES)
        store.save_progress_state(pid, STATE)
        store.save_hand_reference(pid, REF)
        store.save_consent(pid, CONSENT)
        auth.create_account(store, f"{pid}@x.org", "correct horse battery", "patient", pid, pid)
    store.add_audit({"action": "POST /x", "patient_id": A, "status": 200})

    out = store.delete_patient_data(A)
    assert {k: out[k] for k in ("scans", "sessions", "rehab_logs", "accounts")} == {
        "scans": 1, "sessions": 1, "rehab_logs": 1, "accounts": 1}
    assert out["image_paths"] == ["data/scans/scan_alice.png"]
    assert store.list_scans(A) == [] and store.list_sessions(A) == [] and store.export_rehab_logs(A) == []
    for getter in (store.get_next_moves, store.get_progress_state, store.get_hand_reference, store.get_consent):
        assert getter(A) is None
    assert store.get_user_by_email(f"{A}@x.org") is None
    assert store.list_audit(A)  # the trail outlives the record

    assert len(store.list_scans(B)) == 1 and len(store.list_sessions(B)) == 1 and len(store.export_rehab_logs(B)) == 1
    assert store.get_consent(B) == CONSENT and store.get_user_by_email(f"{B}@x.org") is not None
    assert store.delete_patient_data(A)["scans"] == 0  # deleting twice is harmless


def test_export_gathers_one_patients_records(store):
    store.save_patient(A, {"name": "Asha"})
    store.save_scan(A, _scan("e1"))
    store.save_scan(B, _scan("e2"))
    store.save_consent(A, CONSENT)
    data = store.export_patient(A)
    assert data["patient_id"] == A and data["profile"]["name"] == "Asha" and data["consent"] == CONSENT
    assert [s["scan_id"] for s in data["scans"]] == ["e1"]
    json.dumps(data)  # JSON-ready


def test_delete_and_consent_reject_unsafe_ids(store):
    for call in (lambda: store.delete_patient_data("../x"), lambda: store.save_consent("../x", CONSENT)):
        with pytest.raises(ValueError):
            call()


def test_sessions_can_be_recorded_with_past_times(store):
    from datetime import datetime, timedelta, timezone

    start = datetime.now(timezone.utc) - timedelta(days=10)
    s = store.create_session(A, {"exercises": ["fist"], "difficulty": "easy", "affected_hand": "left"}, 1, started_at=start)
    store.add_event(s["session_id"], A, {"gesture": "fist", "match_pct": 0.6})
    done = store.end_session(s["session_id"], A, ended_at=start + timedelta(minutes=5))
    assert 290 <= done["duration_seconds"] <= 310
    got = datetime.fromisoformat(store.list_sessions(A)[0]["started_at"])
    got = got if got.tzinfo else got.astimezone()
    assert abs((got - start).total_seconds()) < 2
