"""
Accounts and login (plan task 29): password hashing, session tokens, and who may see which patient.

  * Passwords: scrypt from the standard library, per-password random salt, parameters stored with the hash so they
    can be raised later without breaking old hashes.
  * Sessions: a random token in an HttpOnly, SameSite=Strict cookie. Only its SHA-256 is stored server side.
  * Unknown email and wrong password take the same time and give the same answer, so accounts cannot be enumerated.
  * Resolving a token costs a database round trip (about 300 ms on a distant Neon region), so results are cached
    in-process for CACHE_SECONDS. Logout and password changes clear this process's cache immediately; another
    server process may still accept the old token for up to CACHE_SECONDS.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import threading
import time
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any

import storage

COOKIE_NAME = "rt_session"
SESSION_HOURS = 12
CACHE_SECONDS = 60
MIN_PASSWORD = 10
MAX_PASSWORD = 200  # scrypt cost grows with input; also stops absurd payloads

_N, _R, _P = 2 ** 15, 8, 1
_MAXMEM = 64 * 1024 * 1024


@dataclass(frozen=True)
class User:
    id: str
    email: str
    role: str
    display_name: str = ""
    patient_id: str | None = None

    @classmethod
    def from_record(cls, rec: dict[str, Any]) -> "User":
        return cls(rec["id"], rec["email"], rec["role"], rec.get("display_name") or "", rec.get("patient_id"))

    def public(self) -> dict[str, Any]:
        return {"id": self.id, "email": self.email, "role": self.role, "display_name": self.display_name, "patient_id": self.patient_id}


# ---- passwords ------------------------------------------------------------------------------------
def _b64(b: bytes) -> str:
    return base64.b64encode(b).decode("ascii")


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=_N, r=_R, p=_P, maxmem=_MAXMEM, dklen=32)
    return f"scrypt${_N}${_R}${_P}${_b64(salt)}${_b64(digest)}"


def verify_password(password: str, stored: str) -> bool:
    try:
        algo, n, r, p, salt, digest = stored.split("$")
        if algo != "scrypt":
            return False
        expected = base64.b64decode(digest)
        actual = hashlib.scrypt(password.encode("utf-8"), salt=base64.b64decode(salt), n=int(n), r=int(r), p=int(p),
                                maxmem=_MAXMEM, dklen=len(expected))
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(actual, expected)


_DUMMY_HASH = hash_password(secrets.token_urlsafe(16))  # verified against when the email is unknown


def password_problem(password: str, email: str = "") -> str | None:
    """Why a new password is unacceptable, or None."""
    if not isinstance(password, str) or len(password) < MIN_PASSWORD:
        return f"Use at least {MIN_PASSWORD} characters."
    if len(password) > MAX_PASSWORD:
        return f"Use at most {MAX_PASSWORD} characters."
    if email and password.lower() == email.lower():
        return "The password must not be your email address."
    if len(set(password)) < 4:
        return "The password is too repetitive."
    return None


def normalise_email(email: str) -> str:
    return (email or "").strip().lower()


# ---- tokens and the cache ------------------------------------------------------------------------
def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


class _Cache:
    def __init__(self) -> None:
        self._items: dict[str, tuple[float, User | None]] = {}
        self._lock = threading.Lock()

    def get(self, key: str) -> tuple[bool, User | None]:
        with self._lock:
            hit = self._items.get(key)
            if hit and time.monotonic() - hit[0] < CACHE_SECONDS:
                return True, hit[1]
            self._items.pop(key, None)
            return False, None

    def put(self, key: str, user: User | None) -> None:
        with self._lock:
            if len(self._items) > 10_000:  # bound memory under a flood of random tokens
                self._items.clear()
            self._items[key] = (time.monotonic(), user)

    def drop(self, key: str | None = None, user_id: str | None = None) -> None:
        with self._lock:
            if key:
                self._items.pop(key, None)
            if user_id:
                for k in [k for k, (_, u) in self._items.items() if u and u.id == user_id]:
                    del self._items[k]

    def clear(self) -> None:
        with self._lock:
            self._items.clear()


cache = _Cache()


# ---- login, logout, resolve ----------------------------------------------------------------------
def login(store: storage.Store, email: str, password: str) -> tuple[User, str, datetime] | None:
    """Returns (user, token, expiry) or None. Always does one scrypt verification, found or not."""
    rec = store.get_user_by_email(normalise_email(email))
    ok = verify_password(password or "", rec["password_hash"] if rec else _DUMMY_HASH)
    if not rec or not ok or rec.get("disabled"):
        return None
    token = secrets.token_urlsafe(32)
    expires = datetime.now(timezone.utc) + timedelta(hours=SESSION_HOURS)
    store.create_auth_session(token_hash(token), rec["id"], expires)
    return User.from_record(rec), token, expires


def resolve(store: storage.Store, token: str | None) -> User | None:
    if not token or len(token) > 200:
        return None
    key = token_hash(token)
    found, user = cache.get(key)
    if found:
        return user
    rec = store.resolve_auth_session(key)
    user = User.from_record(rec) if rec else None
    cache.put(key, user)
    return user


def logout(store: storage.Store, token: str | None) -> None:
    if token:
        key = token_hash(token)
        store.delete_auth_session(key)
        cache.drop(key=key)


def change_password(store: storage.Store, user: User, new_password: str) -> None:
    store.set_password_hash(user.id, hash_password(new_password))
    store.delete_user_sessions(user.id)  # every other device must log in again
    cache.drop(user_id=user.id)


def create_account(store: storage.Store, email: str, password: str, role: str, display_name: str = "",
                   patient_id: str | None = None) -> dict[str, Any]:
    email = normalise_email(email)
    if role not in storage.ROLES:
        raise ValueError("unknown role")
    if "@" not in email or len(email) > 254:
        raise ValueError("Enter a valid email address.")
    problem = password_problem(password, email)
    if problem:
        raise ValueError(problem)
    if (role == "patient") != bool(patient_id):
        raise ValueError("a patient account needs exactly one patient record")
    return store.create_user({
        "id": uuid.uuid4().hex[:16], "email": email, "password_hash": hash_password(password), "role": role,
        "display_name": (display_name or "").strip()[:120], "patient_id": patient_id,
    })


# ---- who may see which patient ---------------------------------------------------------------------
class Forbidden(Exception):
    pass


def resolve_patient(store: storage.Store, user: User, requested: str | None) -> str:
    """The patient id this request may act on. Patients only ever get their own record."""
    if user.role == "patient":
        if not user.patient_id:
            raise Forbidden("This account is not linked to a patient record.")
        return user.patient_id
    pid = storage.validate_id(requested or storage.DEFAULT_PATIENT, "patient id")
    if user.role == "admin":
        return pid
    if not _therapist_owns(store, user.id, pid):
        raise Forbidden("This patient is not assigned to you.")
    return pid


_access: dict[tuple[str, str], tuple[float, bool]] = {}
_access_lock = threading.Lock()


def _therapist_owns(store: storage.Store, therapist_id: str, pid: str) -> bool:
    """Cached like sessions: one database round trip per patient per CACHE_SECONDS, not one per request."""
    key = (therapist_id, pid)
    with _access_lock:
        hit = _access.get(key)
        if hit and time.monotonic() - hit[0] < CACHE_SECONDS:
            return hit[1]
    owns = store.patient_therapist(pid) == therapist_id
    with _access_lock:
        if len(_access) > 10_000:
            _access.clear()
        _access[key] = (time.monotonic(), owns)
    return owns


def forget_access() -> None:
    """Call after any change to which therapist looks after which patient."""
    with _access_lock:
        _access.clear()
