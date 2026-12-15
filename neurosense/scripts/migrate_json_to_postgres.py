"""
Copy the old file-based data (data/patient_profile.json, scans/, sessions/, rehab_training/*.csv) into PostgreSQL.

Safe by default: without --apply it only reports what WOULD be copied. Re-running is harmless: rows that already
exist are skipped. Original timestamps are kept (legacy naive timestamps are read as this machine's local time).
Everything is filed under one patient (default: "default"), because the old files had no patient id.

    python scripts/migrate_json_to_postgres.py                 # dry run
    python scripts/migrate_json_to_postgres.py --apply
    python scripts/migrate_json_to_postgres.py --apply --patient asha-01
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import settings  # noqa: E402
import storage  # noqa: E402


def _when(value: Any, fallback: datetime | None = None) -> datetime | None:
    if not isinstance(value, str) or not value:
        return fallback
    try:
        dt = datetime.fromisoformat(value)
    except ValueError:
        return fallback
    return dt if dt.tzinfo else dt.astimezone()  # naive legacy timestamps are local time


def _read_json(path: Path) -> dict | None:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def migrate(data_dir: Path, store: storage.PgStore, patient: str = storage.DEFAULT_PATIENT, apply: bool = False) -> dict[str, int]:
    from psycopg.types.json import Jsonb

    storage.validate_id(patient, "patient id")
    out = {"patient_profile": 0, "scans_new": 0, "scans_existing": 0, "sessions_new": 0, "sessions_existing": 0,
           "events_new": 0, "rehab_logs_new": 0, "rehab_logs_existing": 0, "skipped_unreadable": 0, "skipped_other_patient": 0}
    t = store.t

    with store._conn() as conn:
        if apply:
            conn.execute(f"INSERT INTO {t['patients']} (id) VALUES (%s) ON CONFLICT (id) DO NOTHING", (patient,))

        # profile: only filled in when the database still holds the empty default, never overwritten
        profile_file = data_dir / ("patient_profile.json" if patient == storage.DEFAULT_PATIENT else f"patients/{patient}.json")
        profile = _read_json(profile_file) if profile_file.exists() else None
        if profile and store.get_patient(patient) == storage.PROFILE_DEFAULTS:
            out["patient_profile"] = 1
            if apply:
                store.save_patient(patient, profile)

        existing_scans = {r["id"] for r in conn.execute(f"SELECT id FROM {t['scans']}").fetchall()}
        for path in sorted((data_dir / "scans").glob("*.json")):
            rec = _read_json(path)
            if rec is None or not storage.ID_RE.match(str(rec.get("scan_id", ""))):
                out["skipped_unreadable"] += 1
                continue
            if rec.get("patient_id", storage.DEFAULT_PATIENT) != patient:
                out["skipped_other_patient"] += 1
                continue
            if rec["scan_id"] in existing_scans:
                out["scans_existing"] += 1
                continue
            out["scans_new"] += 1
            if apply:
                conn.execute(
                    f"INSERT INTO {t['scans']} (id, patient_id, filename, image_path, predicted_class, confidence, result, uploaded_at) "
                    "VALUES (%s, %s, %s, %s, %s, %s, %s, COALESCE(%s, now())) ON CONFLICT (id) DO NOTHING",
                    (rec["scan_id"], patient, rec.get("filename"), rec.get("path"), rec.get("predicted_class"),
                     storage._num(rec.get("confidence")), Jsonb(storage.json_safe(rec)), _when(rec.get("uploaded_at"))),
                )

        existing_sessions = {r["id"] for r in conn.execute(f"SELECT id FROM {t['sessions']}").fetchall()}
        for path in sorted((data_dir / "sessions").glob("*.json")):
            s = _read_json(path)
            sid = str((s or {}).get("session_id", ""))
            started = _when((s or {}).get("started_at"))
            if s is None or not storage.ID_RE.match(sid) or started is None:
                out["skipped_unreadable"] += 1
                continue
            if s.get("patient_id", storage.DEFAULT_PATIENT) != patient:
                out["skipped_other_patient"] += 1
                continue
            if sid in existing_sessions:
                out["sessions_existing"] += 1
                continue
            out["sessions_new"] += 1
            timeline = [e for e in (s.get("timeline") or []) if isinstance(e, dict)]
            out["events_new"] += len(timeline)
            if not apply:
                continue
            status = "completed" if s.get("status") == "completed" else "active"
            conn.execute(
                f"INSERT INTO {t['sessions']} (id, patient_id, status, config, score, total_exercises, exercises_completed, "
                "avg_match, peak_match, duration_seconds, started_at, ended_at) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) ON CONFLICT (id) DO NOTHING",
                (sid, patient, status, Jsonb(storage.json_safe(s.get("config") or {})), storage._int(s.get("score")) or 0,
                 storage._int(s.get("total_exercises")) or 0, storage._int(s.get("exercises_completed")) or 0,
                 storage._num(s.get("avg_match")), storage._num(s.get("peak_match")), storage._int(s.get("duration_seconds")) or 0,
                 started, _when(s.get("ended_at"))),
            )
            for e in timeline:
                typed, extra = storage.split_event(e)
                conn.execute(
                    f"INSERT INTO {t['session_events']} (session_id, at, gesture, match_pct, confidence, frustration, score, extra) "
                    "VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
                    (sid, _when(e.get("time"), started), typed["gesture"], typed["match_pct"], typed["confidence"],
                     typed["frustration"], typed["score"], Jsonb(extra)),
                )

        log_file = data_dir / "rehab_training" / "collected_sessions.csv"
        if log_file.exists():
            # compare instants in UTC: the database returns UTC while the file holds local time, so the strings differ
            seen = {r["logged_at"].astimezone(timezone.utc) for r in conn.execute(
                f"SELECT logged_at FROM {t['rehab_logs']} WHERE patient_id = %s", (patient,)).fetchall()}
            with log_file.open(newline="", encoding="utf-8") as f:
                for row in csv.DictReader(f):
                    if row.get("patient_id", storage.DEFAULT_PATIENT) != patient:
                        out["skipped_other_patient"] += 1
                        continue
                    logged = _when(row.get("logged_at"))
                    if logged is not None and logged.astimezone(timezone.utc) in seen:
                        out["rehab_logs_existing"] += 1
                        continue
                    out["rehab_logs_new"] += 1
                    if apply:
                        values = storage.normalise_rehab_row({k: _csv_value(k, v) for k, v in row.items()})
                        cols = ", ".join(values)
                        marks = ", ".join(f"%({k})s" for k in values)
                        conn.execute(
                            f"INSERT INTO {t['rehab_logs']} (patient_id, logged_at, {cols}) VALUES (%(pid)s, COALESCE(%(at)s, now()), {marks})",
                            {"pid": patient, "at": logged, **values},
                        )
    return out


def _csv_value(key: str, value: str) -> Any:
    if value in ("", None):
        return None
    if key in storage._REHAB_TEXT:
        return value
    try:
        return float(value)
    except ValueError:
        return None


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--apply", action="store_true", help="actually write; without it nothing changes")
    ap.add_argument("--patient", default=storage.DEFAULT_PATIENT)
    ap.add_argument("--data-dir", type=Path, default=settings.BASE_DIR / "data")
    args = ap.parse_args()
    if not settings.get("DATABASE_URL"):
        print("DATABASE_URL is not set; nothing to migrate into.")
        return 1
    store = storage.PgStore()
    try:
        result = migrate(args.data_dir, store, args.patient, apply=args.apply)
    except storage.StoreUnavailable as e:
        print(f"Database unreachable: {e}")
        return 1
    finally:
        store.close()
    print(("APPLIED" if args.apply else "DRY RUN (nothing written)") + f" for patient '{args.patient}':")
    for k, v in result.items():
        print(f"  {k:<24} {v}")
    if not args.apply:
        print("Run again with --apply to copy these rows.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
