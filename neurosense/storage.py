"""
Persistence for patients, scans, sessions and rehab logs behind one interface.

  JsonStore  files under data/ (the original layout; used when DATABASE_URL is not set)
  PgStore    PostgreSQL such as Neon (used when DATABASE_URL is set)

Rules shared by both:
  * Every record belongs to one patient and is only returned for that patient. Until login exists (plan task 29)
    the patient id is an unauthenticated header, so this is separation of data, not access control.
  * Ids that arrive in URLs are validated before touching the filesystem or a query.
  * A database that is down raises StoreUnavailable. There is deliberately no silent fallback to files: two
    stores quietly diverging is worse than an honest 503.
"""
from __future__ import annotations

import csv
import json
import math
import os
import re
import threading
import time
import uuid
from abc import ABC, abstractmethod
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

import settings

DEFAULT_PATIENT = "default"
ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
SCHEMA_RE = re.compile(r"^[a-z_][a-z0-9_]{0,62}$")
MIGRATIONS_DIR = settings.BASE_DIR / "db" / "migrations"
MIGRATION_LOCK_ID = 7312001
MAX_EXTRA_CHARS = 4096

PROFILE_DEFAULTS: dict[str, Any] = {
    "name": "", "age": 0, "affected_side": "right", "condition": "", "therapist": "", "notes": "",
}
REHAB_LOG_FIELDS = [
    "patient_id", "session_num", "stroke_type", "brain_region", "affected_side", "scan_confidence",
    "lesion_coverage_pct", "zones_affected", "avg_severity", "current_difficulty", "avg_match_pct",
    "session_score", "plan_id", "next_difficulty", "avg_frustration", "logged_at",
]
_REHAB_TEXT = {"stroke_type", "brain_region", "affected_side", "current_difficulty", "plan_id", "next_difficulty"}
_REHAB_INT = {"session_num", "zones_affected", "session_score"}
_REHAB_FLOAT = {"scan_confidence", "lesion_coverage_pct", "avg_severity", "avg_match_pct", "avg_frustration"}


class StoreUnavailable(RuntimeError):
    """The backing database could not be reached."""


class AccountExists(ValueError):
    """The email (or the patient) already has an account."""


ROLES = ("admin", "therapist", "patient")
USER_PUBLIC_FIELDS = ("id", "email", "role", "display_name", "patient_id", "disabled", "created_at")


def public_user(user: dict[str, Any]) -> dict[str, Any]:
    """An account without its password hash, safe to return from the API."""
    out = {k: user.get(k) for k in USER_PUBLIC_FIELDS}
    if isinstance(out["created_at"], datetime):
        out["created_at"] = out["created_at"].isoformat()
    out["disabled"] = bool(out["disabled"])
    return out


# ---- helpers --------------------------------------------------------------------------------------
def validate_id(value: Any, what: str = "id") -> str:
    if not isinstance(value, str) or not ID_RE.match(value):
        raise ValueError(f"Invalid {what}: use 1-64 letters, digits, '_' or '-'")
    return value


def new_id() -> str:
    return uuid.uuid4().hex[:16]


def json_safe(obj: Any) -> Any:
    """NaN and infinity are not valid JSON (jsonb rejects them), so they become null."""
    if isinstance(obj, float):
        return obj if math.isfinite(obj) else None
    if isinstance(obj, dict):
        return {str(k): json_safe(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [json_safe(v) for v in obj]
    return obj


def _num(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value) if math.isfinite(value) else None


def _int(value: Any) -> int | None:
    n = _num(value)
    return int(n) if n is not None else None


def split_event(event: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    """Typed fields (None when absent or not numeric) and everything else as JSON-safe extras."""
    typed = {
        "gesture": event.get("gesture") if isinstance(event.get("gesture"), str) else None,
        "match_pct": _num(event.get("match_pct")),
        "confidence": _num(event.get("confidence")),
        "frustration": _num(event.get("frustration")),
        "score": _int(event.get("score")),
    }
    extra = {k: v for k, v in event.items() if k not in typed and k != "time"}
    extra = json_safe(extra)
    if len(json.dumps(extra, default=str)) > MAX_EXTRA_CHARS:
        extra = {"_dropped": "extra fields exceeded the size limit"}
    return typed, extra


def normalise_rehab_row(row: dict[str, Any]) -> dict[str, Any]:
    """Typed, finite values only (anything else becomes None), identically for both stores."""
    out: dict[str, Any] = {}
    for k in REHAB_LOG_FIELDS:
        if k in ("patient_id", "logged_at"):
            continue
        v = row.get(k)
        out[k] = (str(v) if v is not None else None) if k in _REHAB_TEXT else _int(v) if k in _REHAB_INT else _num(v)
    return out


def event_entry(at: str, typed: dict[str, Any], extra: dict[str, Any]) -> dict[str, Any]:
    return {"time": at, **{k: v for k, v in typed.items() if v is not None}, **extra}


def finalize_fields(event_count: int, avg_match: float | None, peak_match: float | None) -> dict[str, Any]:
    """Match values are 0-1 in events and percentages on the session, as the API always reported them."""
    fields: dict[str, Any] = {"exercises_completed": event_count}
    if avg_match is not None and peak_match is not None:
        fields["avg_match"] = round(avg_match * 100, 1)
        fields["peak_match"] = round(peak_match * 100, 1)
    return fields


def _progress_state_body(state: dict[str, Any] | None) -> dict[str, Any]:
    """The stored fields of a carry-over record, without its timestamp. Unknown keys are dropped."""
    state = state or {}
    return {
        "pose_levels": dict(state.get("pose_levels") or {}),
        "pose_streaks": dict(state.get("pose_streaks") or {}),
        "next_difficulty": state.get("next_difficulty") or None,
        "reasons": list(state.get("reasons") or []),
    }


def _carries_something(state: dict[str, Any] | None) -> bool:
    """Worth keeping only if a pose is still eased, a pose has a clean streak, or a next difficulty was decided."""
    body = _progress_state_body(state)
    return bool(body["pose_levels"] or body["pose_streaks"] or body["next_difficulty"])


def _local_naive(dt: datetime | None) -> datetime:
    """JsonStore keeps local, timezone-free times (as it always has); an aware time is converted."""
    if dt is None:
        return datetime.now()
    return dt.astimezone().replace(tzinfo=None) if dt.tzinfo else dt


def _aware(dt: datetime | None) -> datetime:
    """PgStore stores timestamptz; a naive time is read as local time."""
    if dt is None:
        return datetime.now(timezone.utc)
    return dt if dt.tzinfo else dt.astimezone()


def _hand_reference_body(ref: dict[str, Any] | None) -> dict[str, Any]:
    """The stored fields of a healthy-hand reference, without its timestamp."""
    ref = ref or {}
    return {
        "healthy_hand": ref.get("healthy_hand") or None,
        "poses": {str(k): [float(x) for x in v] for k, v in (ref.get("poses") or {}).items()},
    }


def summary_from_timeline(session: dict[str, Any]) -> dict[str, Any]:
    timeline = session.get("timeline") or []
    matches = [m for m in (_num(e.get("match_pct")) for e in timeline) if m is not None]
    strain = [s for s in (_num(e.get("frustration")) for e in timeline) if s is not None]
    return {
        "session_id": session["session_id"],
        "started_at": session.get("started_at"),
        "avg_match": sum(matches) / len(matches) if matches else 0.0,
        "avg_frustration": sum(strain) / len(strain) if strain else 0.0,
        "score": session.get("score", 0),
        "exercises_completed": session.get("exercises_completed", 0),
        "difficulty": (session.get("config") or {}).get("difficulty", "easy"),
    }


# ---- interface ------------------------------------------------------------------------------------
class Store(ABC):
    kind: str

    @abstractmethod
    def get_patient(self, pid: str) -> dict[str, Any]: ...
    @abstractmethod
    def save_patient(self, pid: str, profile: dict[str, Any]) -> dict[str, Any]: ...
    @abstractmethod
    def list_patients(self) -> list[str]: ...

    @abstractmethod
    def save_scan(self, pid: str, record: dict[str, Any]) -> None: ...
    @abstractmethod
    def get_scan(self, scan_id: str, pid: str) -> dict[str, Any] | None: ...
    @abstractmethod
    def list_scans(self, pid: str, limit: int = 50) -> list[dict[str, Any]]: ...

    @abstractmethod
    def create_session(self, pid: str, config: dict[str, Any], total_exercises: int,
                       started_at: datetime | None = None) -> dict[str, Any]: ...
    @abstractmethod
    def get_session(self, session_id: str, pid: str) -> dict[str, Any] | None: ...
    @abstractmethod
    def add_event(self, session_id: str, pid: str, event: dict[str, Any]) -> bool: ...
    @abstractmethod
    def end_session(self, session_id: str, pid: str, ended_at: datetime | None = None) -> dict[str, Any] | None: ...
    @abstractmethod
    def list_sessions(self, pid: str, limit: int = 200) -> list[dict[str, Any]]: ...
    @abstractmethod
    def session_summaries(self, pid: str) -> list[dict[str, Any]]: ...

    @abstractmethod
    def add_rehab_log(self, pid: str, row: dict[str, Any]) -> None: ...
    @abstractmethod
    def export_rehab_logs(self, pid: str | None = None) -> list[dict[str, Any]]: ...

    # moves suggested for the next session: {"suggestions": [...], "at": iso time}, or None when there are none
    @abstractmethod
    def get_next_moves(self, pid: str) -> dict[str, Any] | None: ...
    @abstractmethod
    def save_next_moves(self, pid: str, suggestions: list[dict[str, Any]]) -> dict[str, Any] | None: ...

    def next_moves_for(self, pids: list[str]) -> dict[str, dict[str, Any]]:
        """Suggestions for several patients (only those that have some). PgStore overrides this with one query."""
        found = {pid: self.get_next_moves(pid) for pid in dict.fromkeys(pids)}
        return {pid: v for pid, v in found.items() if v}

    # what carries into the next session: {"pose_levels": {...}, "next_difficulty": ..., "reasons": [...], "at": iso},
    # or None when nothing carries over (see db/migrations/0004_progress_state.sql)
    @abstractmethod
    def get_progress_state(self, pid: str) -> dict[str, Any] | None: ...
    @abstractmethod
    def save_progress_state(self, pid: str, state: dict[str, Any]) -> dict[str, Any] | None: ...

    # the patient's healthy-hand reference: {"healthy_hand": "left"|"right", "poses": {pose: [5 bends]}, "at": iso},
    # or None when none was recorded (db/migrations/0005_hand_reference.sql)
    @abstractmethod
    def get_hand_reference(self, pid: str) -> dict[str, Any] | None: ...
    @abstractmethod
    def save_hand_reference(self, pid: str, ref: dict[str, Any]) -> dict[str, Any] | None: ...

    # consent (consent.py): the stored agreement, or None when never given or withdrawn
    @abstractmethod
    def get_consent(self, pid: str) -> dict[str, Any] | None: ...
    @abstractmethod
    def save_consent(self, pid: str, record: dict[str, Any] | None) -> dict[str, Any] | None: ...

    # audit trail: append-only; nothing in the app edits or removes entries
    @abstractmethod
    def add_audit(self, entry: dict[str, Any]) -> None: ...
    @abstractmethod
    def list_audit(self, patient_id: str | None = None, limit: int = 200) -> list[dict[str, Any]]: ...

    @abstractmethod
    def delete_patient_data(self, pid: str) -> dict[str, Any]:
        """
        Remove everything stored about a patient: profile, consent, scans, sessions, rehab logs, carry-over, reference,
        therapist link and the patient's own login. Returns counts and the scan image paths (relative to the app
        folder) for the caller to delete from disk. Audit entries stay.
        """

    def export_patient(self, pid: str) -> dict[str, Any]:
        """Everything stored about a patient, in one JSON-ready document (data portability)."""
        validate_id(pid, "patient id")
        return json_safe({
            "patient_id": pid,
            "exported_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "profile": self.get_patient(pid),
            "consent": self.get_consent(pid),
            "scans": self.list_scans(pid, limit=10_000),
            "sessions": [self.get_session(s["session_id"], pid) or s for s in self.list_sessions(pid, limit=10_000)],
            "rehab_logs": self.export_rehab_logs(pid),
            "next_moves": self.get_next_moves(pid),
            "progress_state": self.get_progress_state(pid),
            "hand_reference": self.get_hand_reference(pid),
            "access_log": self.list_audit(pid, limit=10_000),
        })

    @abstractmethod
    def ping(self) -> None: ...
    @abstractmethod
    def stats(self) -> dict[str, int]: ...

    # accounts and login sessions (plan task 29)
    @abstractmethod
    def create_user(self, user: dict[str, Any]) -> dict[str, Any]: ...
    @abstractmethod
    def get_user_by_email(self, email: str) -> dict[str, Any] | None: ...
    @abstractmethod
    def list_users(self) -> list[dict[str, Any]]: ...
    @abstractmethod
    def set_password_hash(self, user_id: str, password_hash: str) -> None: ...
    @abstractmethod
    def create_auth_session(self, token_hash: str, user_id: str, expires_at: datetime) -> None: ...
    @abstractmethod
    def resolve_auth_session(self, token_hash: str) -> dict[str, Any] | None: ...
    @abstractmethod
    def delete_auth_session(self, token_hash: str) -> None: ...
    @abstractmethod
    def delete_user_sessions(self, user_id: str) -> None: ...
    @abstractmethod
    def set_patient_therapist(self, pid: str, therapist_id: str | None) -> None: ...
    @abstractmethod
    def patient_therapist(self, pid: str) -> str | None: ...
    @abstractmethod
    def patient_exists(self, pid: str) -> bool: ...
    @abstractmethod
    def list_patients_for(self, therapist_id: str | None) -> list[dict[str, Any]]: ...

    def latest_scan(self, pid: str) -> dict[str, Any] | None:
        scans = self.list_scans(pid, limit=1)
        return scans[0] if scans else None

    def overview(self, pids: list[str]) -> dict[str, dict[str, Any]]:
        """
        For a clinic dashboard: each patient's latest scan and completed-session summaries (oldest first).
        The default asks per patient; PgStore overrides it with batched queries.
        """
        return {pid: {"latest_scan": self.latest_scan(pid), "summaries": self.session_summaries(pid)}
                for pid in dict.fromkeys(pids)}

    def close(self) -> None:
        pass


# ---- files ----------------------------------------------------------------------------------------
class JsonStore(Store):
    kind = "json"

    def __init__(self, data_dir: Path | None = None) -> None:
        self.dir = Path(data_dir) if data_dir else settings.BASE_DIR / "data"
        self.scans_dir = self.dir / "scans"
        self.sessions_dir = self.dir / "sessions"
        self.patients_dir = self.dir / "patients"
        self.log_path = self.dir / "rehab_training" / "collected_sessions.csv"
        for d in (self.scans_dir, self.sessions_dir, self.patients_dir, self.log_path.parent):
            d.mkdir(parents=True, exist_ok=True)
        # One lock for reads and writes: a reader must never see a half-written file, and on Windows a file that is
        # open for reading cannot be replaced.
        self._lock = threading.RLock()

    def _read_json(self, path: Path) -> Any:
        with self._lock:
            return json.loads(path.read_text(encoding="utf-8"))

    def _write_json(self, path: Path, data: Any) -> None:
        """Write to a temporary file and swap it in, so the file on disk is always complete."""
        tmp = path.with_name(f"{path.name}.{uuid.uuid4().hex[:8]}.tmp")
        with self._lock:
            tmp.write_text(json.dumps(data, indent=2, default=str), encoding="utf-8")
            os.replace(tmp, path)

    # patients
    def _profile_path(self, pid: str) -> Path:
        return self.dir / "patient_profile.json" if pid == DEFAULT_PATIENT else self.patients_dir / f"{pid}.json"

    def get_patient(self, pid: str) -> dict[str, Any]:
        validate_id(pid, "patient id")
        path = self._profile_path(pid)
        data = self._read_json(path) if path.exists() else {}
        return {**PROFILE_DEFAULTS, **{k: v for k, v in data.items() if k in PROFILE_DEFAULTS}}

    def save_patient(self, pid: str, profile: dict[str, Any]) -> dict[str, Any]:
        validate_id(pid, "patient id")
        data = {**PROFILE_DEFAULTS, **{k: v for k, v in profile.items() if k in PROFILE_DEFAULTS}}
        self._write_json(self._profile_path(pid), data)
        return data

    def list_patients(self) -> list[str]:
        ids = {p.stem for p in self.patients_dir.glob("*.json")}
        if (self.dir / "patient_profile.json").exists():
            ids.add(DEFAULT_PATIENT)
        return sorted(ids)

    # scans
    def save_scan(self, pid: str, record: dict[str, Any]) -> None:
        scan_id = validate_id(record["scan_id"], "scan id")
        self._write_json(self.scans_dir / f"{scan_id}.json", {**record, "patient_id": pid})

    def _read_scans(self, pid: str) -> list[dict[str, Any]]:
        out = []
        for p in self.scans_dir.glob("*.json"):
            try:
                rec = self._read_json(p)
            except (OSError, ValueError):
                continue
            if isinstance(rec, dict) and rec.get("patient_id", DEFAULT_PATIENT) == pid:
                out.append(rec)
        out.sort(key=lambda r: r.get("uploaded_at", ""), reverse=True)
        return out

    def get_scan(self, scan_id: str, pid: str) -> dict[str, Any] | None:
        if not ID_RE.match(scan_id):
            return None
        path = self.scans_dir / f"{scan_id}.json"
        if not path.exists():
            return None
        try:
            rec = self._read_json(path)
        except (OSError, ValueError):
            return None
        return rec if isinstance(rec, dict) and rec.get("patient_id", DEFAULT_PATIENT) == pid else None

    def list_scans(self, pid: str, limit: int = 50) -> list[dict[str, Any]]:
        return self._read_scans(pid)[:limit]

    # sessions
    def _session_path(self, session_id: str) -> Path | None:
        return self.sessions_dir / f"{session_id}.json" if ID_RE.match(session_id) else None

    def _load_session(self, session_id: str, pid: str) -> dict[str, Any] | None:
        path = self._session_path(session_id)
        if path is None or not path.exists():
            return None
        try:
            session = self._read_json(path)
        except (OSError, ValueError):
            return None
        return session if isinstance(session, dict) and session.get("patient_id", DEFAULT_PATIENT) == pid else None

    def _write_session(self, session: dict[str, Any]) -> None:
        self._write_json(self._session_path(session["session_id"]), session)

    def create_session(self, pid: str, config: dict[str, Any], total_exercises: int,
                       started_at: datetime | None = None) -> dict[str, Any]:
        session = {
            "session_id": new_id(), "patient_id": pid, "status": "active",
            "started_at": _local_naive(started_at).isoformat(), "ended_at": None, "config": config, "score": 0,
            "exercises_completed": 0, "total_exercises": total_exercises, "timeline": [], "duration_seconds": 0,
        }
        with self._lock:
            self._write_session(session)
        return session

    def get_session(self, session_id: str, pid: str) -> dict[str, Any] | None:
        return self._load_session(session_id, pid)

    @staticmethod
    def _recompute(session: dict[str, Any]) -> None:
        matches = [m for m in (_num(e.get("match_pct")) for e in session["timeline"]) if m is not None]
        session.update(finalize_fields(
            len(session["timeline"]), sum(matches) / len(matches) if matches else None, max(matches) if matches else None
        ))

    def add_event(self, session_id: str, pid: str, event: dict[str, Any]) -> bool:
        typed, extra = split_event(event)
        with self._lock:
            session = self._load_session(session_id, pid)
            if session is None:
                return False
            session["timeline"].append(event_entry(datetime.now().isoformat(), typed, extra))
            if typed["score"] is not None:
                session["score"] = typed["score"]
            if session["status"] == "completed":  # a late event must not leave stale averages behind
                self._recompute(session)
            self._write_session(session)
            return True

    def end_session(self, session_id: str, pid: str, ended_at: datetime | None = None) -> dict[str, Any] | None:
        with self._lock:
            session = self._load_session(session_id, pid)
            if session is None:
                return None
            if session["status"] == "completed":
                return session
            now = _local_naive(ended_at)
            session["status"] = "completed"
            session["ended_at"] = now.isoformat()
            session["duration_seconds"] = int((now - datetime.fromisoformat(session["started_at"])).total_seconds())
            if session["timeline"]:
                self._recompute(session)
            self._write_session(session)
            return session

    def list_sessions(self, pid: str, limit: int = 200) -> list[dict[str, Any]]:
        out = []
        for p in self.sessions_dir.glob("*.json"):
            try:
                s = self._read_json(p)
            except (OSError, ValueError):
                continue
            if isinstance(s, dict) and s.get("patient_id", DEFAULT_PATIENT) == pid:
                out.append(s)
        out.sort(key=lambda s: s.get("started_at", ""), reverse=True)
        return out[:limit]

    def session_summaries(self, pid: str) -> list[dict[str, Any]]:
        done = [s for s in self.list_sessions(pid, limit=10_000) if s.get("status") == "completed" and s.get("timeline")]
        done.sort(key=lambda s: s.get("started_at", ""))
        return [summary_from_timeline(s) for s in done]

    # rehab logs
    def add_rehab_log(self, pid: str, row: dict[str, Any]) -> None:
        row = {**normalise_rehab_row(row), "patient_id": pid, "logged_at": datetime.now().isoformat()}
        with self._lock:
            fields = REHAB_LOG_FIELDS
            if self.log_path.exists() and self.log_path.stat().st_size:
                with self.log_path.open(newline="", encoding="utf-8") as f:
                    fields = next(csv.reader(f), REHAB_LOG_FIELDS)
            is_new = not self.log_path.exists() or not self.log_path.stat().st_size
            with self.log_path.open("a", newline="", encoding="utf-8") as f:
                w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore", restval="")
                if is_new:
                    w.writeheader()
                w.writerow(row)

    def export_rehab_logs(self, pid: str | None = None) -> list[dict[str, Any]]:
        if not self.log_path.exists():
            return []
        with self.log_path.open(newline="", encoding="utf-8") as f:
            rows = list(csv.DictReader(f))
        return [r for r in rows if pid is None or r.get("patient_id", DEFAULT_PATIENT) == pid]

    # next-session move suggestions (a folder of its own, so patients/ stays only profiles)
    def _next_moves_path(self, pid: str) -> Path:
        validate_id(pid, "patient id")
        return self.dir / "next_moves" / f"{pid}.json"

    def get_next_moves(self, pid: str) -> dict[str, Any] | None:
        path = self._next_moves_path(pid)
        if not path.exists():
            return None
        data = self._read_json(path)
        return data if data.get("suggestions") else None

    def save_next_moves(self, pid: str, suggestions: list[dict[str, Any]]) -> dict[str, Any] | None:
        path = self._next_moves_path(pid)
        if not suggestions:
            with self._lock:
                path.unlink(missing_ok=True)
            return None
        path.parent.mkdir(parents=True, exist_ok=True)
        record = {"suggestions": suggestions, "at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
        self._write_json(path, record)
        return record

    # carry-over between sessions (its own folder, like next_moves)
    def _progress_state_path(self, pid: str) -> Path:
        validate_id(pid, "patient id")
        return self.dir / "progress_state" / f"{pid}.json"

    def get_progress_state(self, pid: str) -> dict[str, Any] | None:
        path = self._progress_state_path(pid)
        if not path.exists():
            return None
        data = self._read_json(path)
        return data if _carries_something(data) else None

    def save_progress_state(self, pid: str, state: dict[str, Any]) -> dict[str, Any] | None:
        path = self._progress_state_path(pid)
        if not _carries_something(state):
            with self._lock:
                path.unlink(missing_ok=True)
            return None
        path.parent.mkdir(parents=True, exist_ok=True)
        record = {**_progress_state_body(state), "at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
        self._write_json(path, record)
        return record

    def _hand_reference_path(self, pid: str) -> Path:
        validate_id(pid, "patient id")
        return self.dir / "hand_reference" / f"{pid}.json"

    def get_hand_reference(self, pid: str) -> dict[str, Any] | None:
        path = self._hand_reference_path(pid)
        if not path.exists():
            return None
        data = self._read_json(path)
        return data if data.get("poses") else None

    def save_hand_reference(self, pid: str, ref: dict[str, Any]) -> dict[str, Any] | None:
        path = self._hand_reference_path(pid)
        body = _hand_reference_body(ref)
        if not body["poses"]:
            with self._lock:
                path.unlink(missing_ok=True)
            return None
        path.parent.mkdir(parents=True, exist_ok=True)
        record = {**body, "at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
        self._write_json(path, record)
        return record

    # consent
    def _consent_path(self, pid: str) -> Path:
        validate_id(pid, "patient id")
        return self.dir / "consent" / f"{pid}.json"

    def get_consent(self, pid: str) -> dict[str, Any] | None:
        path = self._consent_path(pid)
        return self._read_json(path) if path.exists() else None

    def save_consent(self, pid: str, record: dict[str, Any] | None) -> dict[str, Any] | None:
        path = self._consent_path(pid)
        if not record:
            with self._lock:
                path.unlink(missing_ok=True)
            return None
        path.parent.mkdir(parents=True, exist_ok=True)
        self._write_json(path, dict(record))
        return dict(record)

    # audit trail: one JSON object per line, appended
    @property
    def _audit_path(self) -> Path:
        return self.dir / "audit" / "audit.jsonl"

    def add_audit(self, entry: dict[str, Any]) -> None:
        row = {"at": datetime.now(timezone.utc).isoformat(timespec="seconds"), **json_safe(entry)}
        with self._lock:
            self._audit_path.parent.mkdir(parents=True, exist_ok=True)
            with self._audit_path.open("a", encoding="utf-8") as f:
                f.write(json.dumps(row) + "\n")

    def list_audit(self, patient_id: str | None = None, limit: int = 200) -> list[dict[str, Any]]:
        if not self._audit_path.exists():
            return []
        with self._lock:
            lines = self._audit_path.read_text(encoding="utf-8").splitlines()
        rows = []
        for line in reversed(lines):
            try:
                row = json.loads(line)
            except ValueError:
                continue
            if patient_id is None or row.get("patient_id") == patient_id:
                rows.append(row)
                if len(rows) >= limit:
                    break
        return rows

    def delete_patient_data(self, pid: str) -> dict[str, Any]:
        validate_id(pid, "patient id")
        out: dict[str, Any] = {"scans": 0, "sessions": 0, "rehab_logs": 0, "accounts": 0, "image_paths": []}
        with self._lock:
            for p in list(self.scans_dir.glob("*.json")):
                try:
                    rec = self._read_json(p)
                except (OSError, ValueError):
                    continue
                if isinstance(rec, dict) and rec.get("patient_id", DEFAULT_PATIENT) == pid:
                    if rec.get("path"):
                        out["image_paths"].append(rec["path"])
                    p.unlink(missing_ok=True)
                    out["scans"] += 1
            for p in list(self.sessions_dir.glob("*.json")):
                try:
                    rec = self._read_json(p)
                except (OSError, ValueError):
                    continue
                if isinstance(rec, dict) and rec.get("patient_id", DEFAULT_PATIENT) == pid:
                    p.unlink(missing_ok=True)
                    out["sessions"] += 1
            if self.log_path.exists() and self.log_path.stat().st_size:
                with self.log_path.open(newline="", encoding="utf-8") as f:
                    reader = csv.DictReader(f)
                    fields = reader.fieldnames or REHAB_LOG_FIELDS
                    rows = list(reader)
                keep = [r for r in rows if (r.get("patient_id") or DEFAULT_PATIENT) != pid]
                out["rehab_logs"] = len(rows) - len(keep)
                if out["rehab_logs"]:
                    tmp = self.log_path.with_name(f"{self.log_path.name}.{uuid.uuid4().hex[:8]}.tmp")
                    with tmp.open("w", newline="", encoding="utf-8") as f:
                        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore", restval="")
                        w.writeheader()
                        w.writerows(keep)
                    os.replace(tmp, self.log_path)
            for path in (self._next_moves_path(pid), self._progress_state_path(pid), self._hand_reference_path(pid),
                         self._consent_path(pid), self._profile_path(pid)):
                path.unlink(missing_ok=True)
            links = self._load("patient_therapists.json", {})
            if links.pop(pid, None) is not None or pid in links:
                self._write_json(self._auth_dir / "patient_therapists.json", links)
            users = self._load("users.json", [])
            gone = {u["id"] for u in users if u.get("patient_id") == pid}
            if gone:
                self._write_json(self._auth_dir / "users.json", [u for u in users if u["id"] not in gone])
                sessions = {k: v for k, v in self._load("sessions.json", {}).items() if v["user_id"] not in gone}
                self._write_json(self._auth_dir / "sessions.json", sessions)
            out["accounts"] = len(gone)
        return out

    # ---- accounts and login sessions ----
    @property
    def _auth_dir(self) -> Path:
        d = self.dir / "auth"
        d.mkdir(parents=True, exist_ok=True)
        return d

    def _load(self, name: str, empty: Any) -> Any:
        path = self._auth_dir / name
        return self._read_json(path) if path.exists() else empty

    def create_user(self, user: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            users = self._load("users.json", [])
            if any(u["email"] == user["email"] for u in users):
                raise AccountExists("email already registered")
            if user.get("patient_id") and any(u.get("patient_id") == user["patient_id"] for u in users):
                raise AccountExists("patient already has a login")
            rec = {**{k: user.get(k) for k in ("id", "email", "password_hash", "role", "display_name", "patient_id")},
                   "disabled": False, "created_at": datetime.now(timezone.utc).isoformat()}
            users.append(rec)
            self._write_json(self._auth_dir / "users.json", users)
            return public_user(rec)

    def get_user_by_email(self, email: str) -> dict[str, Any] | None:
        return next((dict(u) for u in self._load("users.json", []) if u["email"] == email), None)

    def list_users(self) -> list[dict[str, Any]]:
        return [public_user(u) for u in sorted(self._load("users.json", []), key=lambda u: u["email"])]

    def set_password_hash(self, user_id: str, password_hash: str) -> None:
        with self._lock:
            users = self._load("users.json", [])
            for u in users:
                if u["id"] == user_id:
                    u["password_hash"] = password_hash
            self._write_json(self._auth_dir / "users.json", users)

    def create_auth_session(self, token_hash: str, user_id: str, expires_at: datetime) -> None:
        with self._lock:
            now = datetime.now(timezone.utc)
            sessions = {k: v for k, v in self._load("sessions.json", {}).items()
                        if datetime.fromisoformat(v["expires_at"]) > now}  # expired ones are dropped on the way
            sessions[token_hash] = {"user_id": user_id, "expires_at": expires_at.isoformat()}
            self._write_json(self._auth_dir / "sessions.json", sessions)

    def resolve_auth_session(self, token_hash: str) -> dict[str, Any] | None:
        with self._lock:
            sess = self._load("sessions.json", {}).get(token_hash)
            if not sess or datetime.fromisoformat(sess["expires_at"]) <= datetime.now(timezone.utc):
                return None
            user = next((u for u in self._load("users.json", []) if u["id"] == sess["user_id"]), None)
        return public_user(user) if user and not user.get("disabled") else None

    def delete_auth_session(self, token_hash: str) -> None:
        with self._lock:
            sessions = self._load("sessions.json", {})
            if sessions.pop(token_hash, None) is not None:
                self._write_json(self._auth_dir / "sessions.json", sessions)

    def delete_user_sessions(self, user_id: str) -> None:
        with self._lock:
            sessions = {k: v for k, v in self._load("sessions.json", {}).items() if v["user_id"] != user_id}
            self._write_json(self._auth_dir / "sessions.json", sessions)

    def set_patient_therapist(self, pid: str, therapist_id: str | None) -> None:
        validate_id(pid, "patient id")
        with self._lock:
            links = self._load("patient_therapists.json", {})
            links[pid] = therapist_id
            self._write_json(self._auth_dir / "patient_therapists.json", links)
            if not self._profile_path(pid).exists():
                self._write_json(self._profile_path(pid), dict(PROFILE_DEFAULTS))

    def patient_therapist(self, pid: str) -> str | None:
        return self._load("patient_therapists.json", {}).get(pid)

    def patient_exists(self, pid: str) -> bool:
        return self._profile_path(pid).exists() or pid in self._load("patient_therapists.json", {})

    def list_patients_for(self, therapist_id: str | None) -> list[dict[str, Any]]:
        links = self._load("patient_therapists.json", {})
        ids = set(self.list_patients()) | set(links)
        rows = [{"id": pid, "name": self.get_patient(pid)["name"], "therapist_id": links.get(pid)} for pid in sorted(ids)]
        return rows if therapist_id is None else [r for r in rows if r["therapist_id"] == therapist_id]

    def ping(self) -> None:
        if not self.dir.exists():
            raise StoreUnavailable("data directory missing")

    def stats(self) -> dict[str, int]:
        return {
            "patients": len(self.list_patients()),
            "scans": sum(1 for _ in self.scans_dir.glob("*.json")),
            "sessions": sum(1 for _ in self.sessions_dir.glob("*.json")),
        }


# ---- PostgreSQL (Neon) ----------------------------------------------------------------------------
class PgStore(Store):
    """
    Round trips matter: Neon can be 300 ms away, so each operation is one statement where it can be (CTEs create
    the patient row, read a session with its events, add an event) and never re-reads what it just wrote.
    """

    kind = "postgres"
    IDLE_CHECK_SECONDS = 20  # a connection used more recently than this is trusted without a health check

    def __init__(
        self, url: str | None = None, schema: str = "public", pool_max: int | None = None,
        open_timeout: float = 30, connect_timeout: int = 15,
    ) -> None:
        if not SCHEMA_RE.match(schema):
            raise ValueError("schema must be lower-case letters, digits and underscores")
        self.url = url or settings.database_url()
        self.schema = schema
        self.pool_max = pool_max or int(settings.get("DB_POOL_MAX", "5"))
        self.open_timeout, self.connect_timeout = open_timeout, connect_timeout
        self._pool = None
        self._ready = False
        self._guard = threading.Lock()
        self.t = {n: f'"{schema}"."{n}"' for n in (
            "patients", "scans", "sessions", "session_events", "rehab_logs", "users", "auth_sessions", "audit_log",
        )}

    # ---- connection handling ----
    def _check_connection(self, conn) -> None:
        from psycopg_pool import ConnectionPool

        if time.monotonic() - getattr(conn, "_ns_used", 0.0) >= self.IDLE_CHECK_SECONDS:
            ConnectionPool.check_connection(conn)  # raises if Neon closed it while the compute slept

    def _get_pool(self):
        with self._guard:
            if self._pool is None:
                import psycopg
                from psycopg.rows import dict_row
                from psycopg_pool import ConnectionPool, PoolTimeout

                def stamp(conn) -> None:
                    conn._ns_used = time.monotonic()

                pool = ConnectionPool(
                    self.url, min_size=1, max_size=self.pool_max, open=False, timeout=20, max_idle=240,
                    # prepare_threshold=None: Neon's pooled endpoint is PgBouncer, where automatic prepared
                    # statements are not safe. autocommit: psycopg otherwise spends two extra round trips per
                    # operation on BEGIN and COMMIT, and each operation here is a single atomic statement anyway.
                    kwargs={"row_factory": dict_row, "prepare_threshold": None, "autocommit": True,
                            "connect_timeout": self.connect_timeout},
                    configure=stamp, check=self._check_connection, name="neurosense",
                )
                try:
                    pool.open(wait=True, timeout=self.open_timeout)
                except (PoolTimeout, psycopg.OperationalError) as e:
                    pool.close()
                    raise StoreUnavailable(f"database unreachable: {_short(e)}") from e
                self._pool = pool
            return self._pool

    @contextmanager
    def _conn(self, migrate: bool = True) -> Iterator[Any]:
        import psycopg
        from psycopg_pool import PoolTimeout

        if migrate and not self._ready:
            self.migrate()
        try:
            with self._get_pool().connection() as conn:
                try:
                    yield conn
                finally:
                    conn._ns_used = time.monotonic()
        except (psycopg.OperationalError, PoolTimeout) as e:
            raise StoreUnavailable(f"database unavailable: {_short(e)}") from e

    def migrate(self) -> list[str]:
        """Apply db/migrations/NNNN_*.sql that are not recorded yet, all in one transaction."""
        applied_now: list[str] = []
        with self._conn(migrate=False) as conn, conn.transaction():
            conn.execute(f'CREATE SCHEMA IF NOT EXISTS "{self.schema}"')
            conn.execute(f'SET LOCAL search_path TO "{self.schema}"')
            conn.execute("SELECT pg_advisory_xact_lock(%s)", (MIGRATION_LOCK_ID,))
            conn.execute(
                "CREATE TABLE IF NOT EXISTS schema_migrations ("
                "version integer PRIMARY KEY, name text NOT NULL, applied_at timestamptz NOT NULL DEFAULT now())"
            )
            done = {r["version"] for r in conn.execute("SELECT version FROM schema_migrations").fetchall()}
            for path in sorted(MIGRATIONS_DIR.glob("[0-9][0-9][0-9][0-9]_*.sql")):
                version = int(path.name[:4])
                if version in done:
                    continue
                conn.execute(path.read_text(encoding="utf-8"))
                conn.execute("INSERT INTO schema_migrations (version, name) VALUES (%s, %s)", (version, path.name))
                applied_now.append(path.name)
        self._ready = True
        return applied_now

    # a CTE that creates the patient row if needed, so the statement after it can reference it in the same trip
    def _with_patient(self) -> str:
        return f"WITH p AS (INSERT INTO {self.t['patients']} (id) VALUES (%(pid)s) ON CONFLICT (id) DO NOTHING) "

    # ---- patients ----
    def get_patient(self, pid: str) -> dict[str, Any]:
        validate_id(pid, "patient id")
        with self._conn() as conn:
            row = conn.execute(
                f"SELECT name, age, affected_side, condition, therapist, notes FROM {self.t['patients']} WHERE id = %s", (pid,)
            ).fetchone()
        return {**PROFILE_DEFAULTS, **(row or {})}

    def save_patient(self, pid: str, profile: dict[str, Any]) -> dict[str, Any]:
        validate_id(pid, "patient id")
        data = {**PROFILE_DEFAULTS, **{k: v for k, v in profile.items() if k in PROFILE_DEFAULTS}}
        with self._conn() as conn:
            conn.execute(
                f"INSERT INTO {self.t['patients']} (id, name, age, affected_side, condition, therapist, notes) "
                "VALUES (%(id)s, %(name)s, %(age)s, %(affected_side)s, %(condition)s, %(therapist)s, %(notes)s) "
                "ON CONFLICT (id) DO UPDATE SET name = EXCLUDED.name, age = EXCLUDED.age, "
                "affected_side = EXCLUDED.affected_side, condition = EXCLUDED.condition, "
                "therapist = EXCLUDED.therapist, notes = EXCLUDED.notes, updated_at = now()",
                {"id": pid, **data},
            )
        return data

    def list_patients(self) -> list[str]:
        with self._conn() as conn:
            return [r["id"] for r in conn.execute(f"SELECT id FROM {self.t['patients']} ORDER BY id").fetchall()]

    # ---- scans ----
    def save_scan(self, pid: str, record: dict[str, Any]) -> None:
        from psycopg.types.json import Jsonb

        scan_id = validate_id(record["scan_id"], "scan id")
        with self._conn() as conn:
            conn.execute(
                self._with_patient()
                + f"INSERT INTO {self.t['scans']} (id, patient_id, filename, image_path, predicted_class, confidence, result) "
                "VALUES (%(id)s, %(pid)s, %(filename)s, %(path)s, %(cls)s, %(conf)s, %(result)s)",
                {"id": scan_id, "pid": pid, "filename": record.get("filename"), "path": record.get("path"),
                 "cls": record.get("predicted_class"), "conf": _num(record.get("confidence")), "result": Jsonb(json_safe(record))},
            )

    @staticmethod
    def _scan_out(row: dict[str, Any]) -> dict[str, Any]:
        return {**row["result"], "scan_id": row["id"], "patient_id": row["patient_id"], "uploaded_at": row["uploaded_at"].isoformat()}

    def get_scan(self, scan_id: str, pid: str) -> dict[str, Any] | None:
        if not ID_RE.match(scan_id):
            return None
        with self._conn() as conn:
            row = conn.execute(
                f"SELECT id, patient_id, result, uploaded_at FROM {self.t['scans']} WHERE id = %s AND patient_id = %s",
                (scan_id, pid),
            ).fetchone()
        return self._scan_out(row) if row else None

    def list_scans(self, pid: str, limit: int = 50) -> list[dict[str, Any]]:
        with self._conn() as conn:
            rows = conn.execute(
                f"SELECT id, patient_id, result, uploaded_at FROM {self.t['scans']} WHERE patient_id = %s "
                "ORDER BY uploaded_at DESC LIMIT %s", (pid, limit),
            ).fetchall()
        return [self._scan_out(r) for r in rows]

    # ---- sessions ----
    @property
    def _session_with_events(self) -> str:
        """A session row plus its events as one JSON array, so reading a session is one round trip."""
        return (
            "SELECT s.*, COALESCE((SELECT jsonb_agg(to_jsonb(e) - 'session_id' - 'id' ORDER BY e.at, e.id) "
            f"FROM {self.t['session_events']} e WHERE e.session_id = s.id), '[]'::jsonb) AS events "
            f"FROM {self.t['sessions']} s "
        )

    @staticmethod
    def _session_out(row: dict[str, Any]) -> dict[str, Any]:
        typed_keys = ("gesture", "match_pct", "confidence", "frustration", "score")
        out = {
            "session_id": row["id"], "patient_id": row["patient_id"], "status": row["status"],
            "started_at": row["started_at"].isoformat(),
            "ended_at": row["ended_at"].isoformat() if row["ended_at"] else None,
            "config": row["config"], "score": row["score"], "exercises_completed": row["exercises_completed"],
            "total_exercises": row["total_exercises"], "duration_seconds": row["duration_seconds"],
            "timeline": [event_entry(e["at"], {k: e.get(k) for k in typed_keys}, e.get("extra") or {}) for e in row["events"]],
        }
        if row["avg_match"] is not None:
            out["avg_match"], out["peak_match"] = row["avg_match"], row["peak_match"]
        return out

    def create_session(self, pid: str, config: dict[str, Any], total_exercises: int,
                       started_at: datetime | None = None) -> dict[str, Any]:
        from psycopg.types.json import Jsonb

        with self._conn() as conn:
            row = conn.execute(
                self._with_patient()
                + f"INSERT INTO {self.t['sessions']} (id, patient_id, status, config, total_exercises, started_at) "
                "VALUES (%(id)s, %(pid)s, 'active', %(config)s, %(total)s, %(now)s) RETURNING *",
                {"id": new_id(), "pid": pid, "config": Jsonb(json_safe(config)), "total": total_exercises,
                 "now": _aware(started_at)},
            ).fetchone()
        return self._session_out({**row, "events": []})

    def get_session(self, session_id: str, pid: str) -> dict[str, Any] | None:
        if not ID_RE.match(session_id):
            return None
        with self._conn() as conn:
            row = conn.execute(self._session_with_events + "WHERE s.id = %s AND s.patient_id = %s", (session_id, pid)).fetchone()
        return self._session_out(row) if row else None

    def _refresh_stats(self, conn, session_id: str) -> None:
        conn.execute(
            f"UPDATE {self.t['sessions']} s SET exercises_completed = e.n, "
            "avg_match = ROUND((e.a * 100)::numeric, 1)::double precision, "
            "peak_match = ROUND((e.m * 100)::numeric, 1)::double precision "
            "FROM (SELECT count(*) AS n, avg(match_pct) AS a, max(match_pct) AS m "
            f"      FROM {self.t['session_events']} WHERE session_id = %(sid)s) e WHERE s.id = %(sid)s",
            {"sid": session_id},
        )

    def add_event(self, session_id: str, pid: str, event: dict[str, Any]) -> bool:
        from psycopg.types.json import Jsonb

        if not ID_RE.match(session_id):
            return False
        typed, extra = split_event(event)
        with self._conn() as conn:
            row = conn.execute(
                f"WITH s AS (SELECT id, status FROM {self.t['sessions']} WHERE id = %(sid)s AND patient_id = %(pid)s FOR UPDATE), "
                f"ins AS (INSERT INTO {self.t['session_events']} (session_id, gesture, match_pct, confidence, frustration, score, extra) "
                "  SELECT id, %(gesture)s::text, %(match)s::double precision, %(conf)s::double precision, "
                "         %(frus)s::double precision, %(score)s::integer, %(extra)s::jsonb FROM s RETURNING 1), "
                f"upd AS (UPDATE {self.t['sessions']} t SET score = COALESCE(%(score)s::integer, t.score) FROM s WHERE t.id = s.id RETURNING 1) "
                "SELECT status FROM s",
                {"sid": session_id, "pid": pid, "gesture": typed["gesture"], "match": typed["match_pct"], "conf": typed["confidence"],
                 "frus": typed["frustration"], "score": typed["score"], "extra": Jsonb(extra)},
            ).fetchone()
            if row is None:
                return False
            if row["status"] == "completed":  # a late event must not leave stale averages behind
                self._refresh_stats(conn, session_id)
        return True

    def end_session(self, session_id: str, pid: str, ended_at: datetime | None = None) -> dict[str, Any] | None:
        if not ID_RE.match(session_id):
            return None
        now = _aware(ended_at)
        with self._conn() as conn:
            conn.execute(
                f"UPDATE {self.t['sessions']} s SET status = 'completed', ended_at = %(now)s, "
                "duration_seconds = GREATEST(0, EXTRACT(EPOCH FROM (%(now)s::timestamptz - s.started_at))::integer), "
                "exercises_completed = e.n, "
                "avg_match = ROUND((e.a * 100)::numeric, 1)::double precision, "
                "peak_match = ROUND((e.m * 100)::numeric, 1)::double precision "
                "FROM (SELECT count(*) AS n, avg(match_pct) AS a, max(match_pct) AS m "
                f"      FROM {self.t['session_events']} WHERE session_id = %(sid)s) e "
                "WHERE s.id = %(sid)s AND s.patient_id = %(pid)s AND s.status <> 'completed'",
                {"now": now, "sid": session_id, "pid": pid},
            )
            row = conn.execute(self._session_with_events + "WHERE s.id = %s AND s.patient_id = %s", (session_id, pid)).fetchone()
        return self._session_out(row) if row else None

    def list_sessions(self, pid: str, limit: int = 200) -> list[dict[str, Any]]:
        with self._conn() as conn:
            rows = conn.execute(
                self._session_with_events + "WHERE s.patient_id = %s ORDER BY s.started_at DESC LIMIT %s", (pid, limit)
            ).fetchall()
        return [self._session_out(r) for r in rows]

    def session_summaries(self, pid: str) -> list[dict[str, Any]]:
        with self._conn() as conn:
            rows = conn.execute(
                f"SELECT s.id, s.started_at, s.score, s.exercises_completed, s.config->>'difficulty' AS difficulty, "
                "avg(e.match_pct) AS avg_match, avg(e.frustration) AS avg_frustration "
                f"FROM {self.t['sessions']} s JOIN {self.t['session_events']} e ON e.session_id = s.id "
                "WHERE s.patient_id = %s AND s.status = 'completed' GROUP BY s.id ORDER BY s.started_at", (pid,),
            ).fetchall()
        return [
            {"session_id": r["id"], "started_at": r["started_at"].isoformat(), "avg_match": r["avg_match"] or 0.0,
             "avg_frustration": r["avg_frustration"] or 0.0, "score": r["score"],
             "exercises_completed": r["exercises_completed"], "difficulty": r["difficulty"] or "easy"}
            for r in rows
        ]

    def overview(self, pids: list[str]) -> dict[str, dict[str, Any]]:
        """Two round trips for any number of patients: latest scan per patient, then all session summaries."""
        ids = list(dict.fromkeys(pids))
        out: dict[str, dict[str, Any]] = {pid: {"latest_scan": None, "summaries": []} for pid in ids}
        if not ids:
            return out
        with self._conn() as conn:
            scans = conn.execute(
                f"SELECT DISTINCT ON (patient_id) id, patient_id, result, uploaded_at FROM {self.t['scans']} "
                "WHERE patient_id = ANY(%s) ORDER BY patient_id, uploaded_at DESC", (ids,),
            ).fetchall()
            sums = conn.execute(
                f"SELECT s.patient_id, s.id, s.started_at, s.score, s.exercises_completed, "
                "s.config->>'difficulty' AS difficulty, avg(e.match_pct) AS avg_match, avg(e.frustration) AS avg_frustration "
                f"FROM {self.t['sessions']} s JOIN {self.t['session_events']} e ON e.session_id = s.id "
                "WHERE s.patient_id = ANY(%s) AND s.status = 'completed' GROUP BY s.id ORDER BY s.patient_id, s.started_at",
                (ids,),
            ).fetchall()
        for r in scans:
            out[r["patient_id"]]["latest_scan"] = self._scan_out(r)
        for r in sums:
            out[r["patient_id"]]["summaries"].append(
                {"session_id": r["id"], "started_at": r["started_at"].isoformat(), "avg_match": r["avg_match"] or 0.0,
                 "avg_frustration": r["avg_frustration"] or 0.0, "score": r["score"],
                 "exercises_completed": r["exercises_completed"], "difficulty": r["difficulty"] or "easy"})
        return out

    # ---- rehab logs ----
    def add_rehab_log(self, pid: str, row: dict[str, Any]) -> None:
        values = normalise_rehab_row(row)
        cols = ", ".join(values)
        marks = ", ".join(f"%({k})s" for k in values)
        with self._conn() as conn:
            conn.execute(
                self._with_patient() + f"INSERT INTO {self.t['rehab_logs']} (patient_id, {cols}) VALUES (%(pid)s, {marks})",
                {"pid": pid, **values},
            )

    def export_rehab_logs(self, pid: str | None = None) -> list[dict[str, Any]]:
        with self._conn() as conn:
            rows = conn.execute(
                f"SELECT * FROM {self.t['rehab_logs']} WHERE (%s::text IS NULL OR patient_id = %s) ORDER BY id", (pid, pid)
            ).fetchall()
        return [{**{k: r[k] for k in REHAB_LOG_FIELDS if k != "logged_at"}, "logged_at": r["logged_at"].isoformat()} for r in rows]

    # ---- next-session move suggestions ----
    @staticmethod
    def _moves_out(row: dict[str, Any] | None) -> dict[str, Any] | None:
        if not row or not row["next_moves"]:
            return None
        return {"suggestions": row["next_moves"], "at": row["next_moves_at"].isoformat(timespec="seconds")}

    def get_next_moves(self, pid: str) -> dict[str, Any] | None:
        validate_id(pid, "patient id")
        with self._conn() as conn:
            row = conn.execute(f"SELECT next_moves, next_moves_at FROM {self.t['patients']} WHERE id = %s", (pid,)).fetchone()
        return self._moves_out(row)

    def save_next_moves(self, pid: str, suggestions: list[dict[str, Any]]) -> dict[str, Any] | None:
        from psycopg.types.json import Jsonb

        validate_id(pid, "patient id")
        value = Jsonb(suggestions) if suggestions else None
        with self._conn() as conn:
            row = conn.execute(
                f"INSERT INTO {self.t['patients']} (id, next_moves, next_moves_at) "
                "VALUES (%(pid)s, %(v)s, %(at)s) "
                "ON CONFLICT (id) DO UPDATE SET next_moves = EXCLUDED.next_moves, next_moves_at = EXCLUDED.next_moves_at, "
                "updated_at = now() RETURNING next_moves, next_moves_at",
                {"pid": pid, "v": value, "at": datetime.now(timezone.utc) if suggestions else None},
            ).fetchone()
        return self._moves_out(row)

    def next_moves_for(self, pids: list[str]) -> dict[str, dict[str, Any]]:
        ids = list(dict.fromkeys(pids))
        if not ids:
            return {}
        with self._conn() as conn:
            rows = conn.execute(
                f"SELECT id, next_moves, next_moves_at FROM {self.t['patients']} "
                "WHERE id = ANY(%s) AND next_moves IS NOT NULL", (ids,),
            ).fetchall()
        return {r["id"]: self._moves_out(r) for r in rows}

    # ---- carry-over between sessions ----
    @staticmethod
    def _progress_out(row: dict[str, Any] | None) -> dict[str, Any] | None:
        if not row or not _carries_something(row["progress_state"]):
            return None
        return {**_progress_state_body(row["progress_state"]), "at": row["progress_state_at"].isoformat(timespec="seconds")}

    def get_progress_state(self, pid: str) -> dict[str, Any] | None:
        validate_id(pid, "patient id")
        with self._conn() as conn:
            row = conn.execute(
                f"SELECT progress_state, progress_state_at FROM {self.t['patients']} WHERE id = %s", (pid,)
            ).fetchone()
        return self._progress_out(row)

    def save_progress_state(self, pid: str, state: dict[str, Any]) -> dict[str, Any] | None:
        from psycopg.types.json import Jsonb

        validate_id(pid, "patient id")
        keep = _carries_something(state)
        with self._conn() as conn:
            row = conn.execute(
                f"INSERT INTO {self.t['patients']} (id, progress_state, progress_state_at) "
                "VALUES (%(pid)s, %(v)s, %(at)s) "
                "ON CONFLICT (id) DO UPDATE SET progress_state = EXCLUDED.progress_state, "
                "progress_state_at = EXCLUDED.progress_state_at, updated_at = now() "
                "RETURNING progress_state, progress_state_at",
                {
                    "pid": pid,
                    "v": Jsonb(_progress_state_body(state)) if keep else None,
                    "at": datetime.now(timezone.utc) if keep else None,
                },
            ).fetchone()
        return self._progress_out(row)

    # ---- healthy-hand reference ----
    @staticmethod
    def _reference_out(row: dict[str, Any] | None) -> dict[str, Any] | None:
        if not row or not row["hand_reference"] or not row["hand_reference"].get("poses"):
            return None
        return {**_hand_reference_body(row["hand_reference"]), "at": row["hand_reference_at"].isoformat(timespec="seconds")}

    def get_hand_reference(self, pid: str) -> dict[str, Any] | None:
        validate_id(pid, "patient id")
        with self._conn() as conn:
            row = conn.execute(
                f"SELECT hand_reference, hand_reference_at FROM {self.t['patients']} WHERE id = %s", (pid,)
            ).fetchone()
        return self._reference_out(row)

    def save_hand_reference(self, pid: str, ref: dict[str, Any]) -> dict[str, Any] | None:
        from psycopg.types.json import Jsonb

        validate_id(pid, "patient id")
        body = _hand_reference_body(ref)
        keep = bool(body["poses"])
        with self._conn() as conn:
            row = conn.execute(
                f"INSERT INTO {self.t['patients']} (id, hand_reference, hand_reference_at) "
                "VALUES (%(pid)s, %(v)s, %(at)s) "
                "ON CONFLICT (id) DO UPDATE SET hand_reference = EXCLUDED.hand_reference, "
                "hand_reference_at = EXCLUDED.hand_reference_at, updated_at = now() "
                "RETURNING hand_reference, hand_reference_at",
                {"pid": pid, "v": Jsonb(body) if keep else None, "at": datetime.now(timezone.utc) if keep else None},
            ).fetchone()
        return self._reference_out(row)

    # ---- consent ----
    def get_consent(self, pid: str) -> dict[str, Any] | None:
        validate_id(pid, "patient id")
        with self._conn() as conn:
            row = conn.execute(f"SELECT consent FROM {self.t['patients']} WHERE id = %s", (pid,)).fetchone()
        return row["consent"] if row and row["consent"] else None

    def save_consent(self, pid: str, record: dict[str, Any] | None) -> dict[str, Any] | None:
        from psycopg.types.json import Jsonb

        validate_id(pid, "patient id")
        with self._conn() as conn:
            row = conn.execute(
                f"INSERT INTO {self.t['patients']} (id, consent) VALUES (%(pid)s, %(v)s) "
                "ON CONFLICT (id) DO UPDATE SET consent = EXCLUDED.consent, updated_at = now() RETURNING consent",
                {"pid": pid, "v": Jsonb(dict(record)) if record else None},
            ).fetchone()
        return row["consent"] if row and row["consent"] else None

    # ---- audit trail ----
    def add_audit(self, entry: dict[str, Any]) -> None:
        from psycopg.types.json import Jsonb

        e = json_safe(entry)
        with self._conn() as conn:
            conn.execute(
                f"INSERT INTO {self.t['audit_log']} (actor_id, actor_role, action, patient_id, status, detail) "
                "VALUES (%(actor_id)s, %(actor_role)s, %(action)s, %(patient_id)s, %(status)s, %(detail)s)",
                {"actor_id": e.get("actor_id"), "actor_role": e.get("actor_role"), "action": e.get("action", ""),
                 "patient_id": e.get("patient_id"), "status": e.get("status"), "detail": Jsonb(e.get("detail") or {})},
            )

    def list_audit(self, patient_id: str | None = None, limit: int = 200) -> list[dict[str, Any]]:
        with self._conn() as conn:
            rows = conn.execute(
                f"SELECT at, actor_id, actor_role, action, patient_id, status, detail FROM {self.t['audit_log']} "
                "WHERE (%(pid)s::text IS NULL OR patient_id = %(pid)s) ORDER BY at DESC, id DESC LIMIT %(n)s",
                {"pid": patient_id, "n": max(1, min(int(limit), 10_000))},
            ).fetchall()
        return [{**r, "at": r["at"].isoformat(timespec="seconds")} for r in rows]

    def delete_patient_data(self, pid: str) -> dict[str, Any]:
        validate_id(pid, "patient id")
        # One statement: the counts read the snapshot from before the delete, and the delete cascades to scans,
        # sessions (and their events), rehab logs and the patient's own login (and its login sessions).
        with self._conn() as conn:
            row = conn.execute(
                f"""WITH sc AS (SELECT count(*) AS n, coalesce(array_agg(image_path) FILTER (WHERE image_path IS NOT NULL),
                                                              '{{}}') AS paths
                                FROM {self.t['scans']} WHERE patient_id = %(pid)s),
                         se AS (SELECT count(*) AS n FROM {self.t['sessions']} WHERE patient_id = %(pid)s),
                         rl AS (SELECT count(*) AS n FROM {self.t['rehab_logs']} WHERE patient_id = %(pid)s),
                         us AS (SELECT count(*) AS n FROM {self.t['users']} WHERE patient_id = %(pid)s),
                         gone AS (DELETE FROM {self.t['patients']} WHERE id = %(pid)s RETURNING id)
                    SELECT sc.n AS scans, sc.paths, se.n AS sessions, rl.n AS rehab_logs, us.n AS accounts,
                           (SELECT count(*) FROM gone) AS patients
                    FROM sc, se, rl, us""",
                {"pid": pid},
            ).fetchone()
        return {"scans": row["scans"], "sessions": row["sessions"], "rehab_logs": row["rehab_logs"],
                "accounts": row["accounts"], "image_paths": list(row["paths"] or [])}

    # ---- accounts and login sessions ----
    def create_user(self, user: dict[str, Any]) -> dict[str, Any]:
        import psycopg

        try:
            with self._conn() as conn:
                row = conn.execute(
                    f"INSERT INTO {self.t['users']} (id, email, password_hash, role, display_name, patient_id) "
                    "VALUES (%(id)s, %(email)s, %(password_hash)s, %(role)s, %(display_name)s, %(patient_id)s) RETURNING *",
                    {k: user.get(k) for k in ("id", "email", "password_hash", "role", "display_name", "patient_id")},
                ).fetchone()
        except psycopg.errors.UniqueViolation as e:
            raise AccountExists("email or patient already has an account") from e
        return public_user(row)

    def get_user_by_email(self, email: str) -> dict[str, Any] | None:
        with self._conn() as conn:
            return conn.execute(f"SELECT * FROM {self.t['users']} WHERE email = %s", (email,)).fetchone()

    def list_users(self) -> list[dict[str, Any]]:
        with self._conn() as conn:
            return [public_user(r) for r in conn.execute(f"SELECT * FROM {self.t['users']} ORDER BY email").fetchall()]

    def set_password_hash(self, user_id: str, password_hash: str) -> None:
        with self._conn() as conn:
            conn.execute(f"UPDATE {self.t['users']} SET password_hash = %s WHERE id = %s", (password_hash, user_id))

    def create_auth_session(self, token_hash: str, user_id: str, expires_at: datetime) -> None:
        with self._conn() as conn:
            # one statement: drop expired sessions and add the new one
            conn.execute(
                f"WITH gone AS (DELETE FROM {self.t['auth_sessions']} WHERE expires_at <= now()) "
                f"INSERT INTO {self.t['auth_sessions']} (token_hash, user_id, expires_at) VALUES (%s, %s, %s)",
                (token_hash, user_id, expires_at),
            )

    def resolve_auth_session(self, token_hash: str) -> dict[str, Any] | None:
        with self._conn() as conn:
            row = conn.execute(
                f"SELECT u.* FROM {self.t['auth_sessions']} s JOIN {self.t['users']} u ON u.id = s.user_id "
                "WHERE s.token_hash = %s AND s.expires_at > now() AND NOT u.disabled", (token_hash,),
            ).fetchone()
        return public_user(row) if row else None

    def delete_auth_session(self, token_hash: str) -> None:
        with self._conn() as conn:
            conn.execute(f"DELETE FROM {self.t['auth_sessions']} WHERE token_hash = %s", (token_hash,))

    def delete_user_sessions(self, user_id: str) -> None:
        with self._conn() as conn:
            conn.execute(f"DELETE FROM {self.t['auth_sessions']} WHERE user_id = %s", (user_id,))

    def set_patient_therapist(self, pid: str, therapist_id: str | None) -> None:
        validate_id(pid, "patient id")
        with self._conn() as conn:
            conn.execute(
                f"INSERT INTO {self.t['patients']} (id, therapist_id) VALUES (%s, %s) "
                "ON CONFLICT (id) DO UPDATE SET therapist_id = EXCLUDED.therapist_id, updated_at = now()",
                (pid, therapist_id),
            )

    def patient_therapist(self, pid: str) -> str | None:
        with self._conn() as conn:
            row = conn.execute(f"SELECT therapist_id FROM {self.t['patients']} WHERE id = %s", (pid,)).fetchone()
        return row["therapist_id"] if row else None

    def patient_exists(self, pid: str) -> bool:
        with self._conn() as conn:
            return conn.execute(f"SELECT 1 FROM {self.t['patients']} WHERE id = %s", (pid,)).fetchone() is not None

    def list_patients_for(self, therapist_id: str | None) -> list[dict[str, Any]]:
        with self._conn() as conn:
            rows = conn.execute(
                f"SELECT id, name, therapist_id FROM {self.t['patients']} "
                "WHERE (%s::text IS NULL OR therapist_id = %s) ORDER BY id", (therapist_id, therapist_id),
            ).fetchall()
        return [dict(r) for r in rows]

    # ---- ops ----
    def ping(self) -> None:
        with self._conn() as conn:
            conn.execute("SELECT 1")

    def stats(self) -> dict[str, int]:
        with self._conn() as conn:
            row = conn.execute(
                f"SELECT (SELECT count(*) FROM {self.t['patients']}) AS patients, "
                f"(SELECT count(*) FROM {self.t['scans']}) AS scans, (SELECT count(*) FROM {self.t['sessions']}) AS sessions"
            ).fetchone()
        return {k: int(v) for k, v in row.items()}

    def close(self) -> None:
        with self._guard:
            if self._pool is not None:
                self._pool.close()
                self._pool = None


def _short(e: Exception) -> str:
    return " ".join(str(e).split())[:140]


def make_store() -> Store:
    return PgStore() if settings.get("DATABASE_URL") else JsonStore()
