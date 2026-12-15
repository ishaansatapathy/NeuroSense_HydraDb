"""
Loads neurosense/.env into os.environ (real environment variables win), so every
script and the server read keys the same way. Import this before any SDK that
reads credentials at import time (the Kaggle SDK does).
"""
from __future__ import annotations

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
ENV_PATH = BASE_DIR / ".env"

# Teknofest 2021 head CT slices: no stroke / ischemia / bleeding. Override with KAGGLE_DATASET in .env.
DEFAULT_KAGGLE_DATASET = "ozguraslank/brain-stroke-ct-dataset"


def load_env(path: Path = ENV_PATH) -> None:
    if not path.exists():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key, value = key.strip(), value.strip().strip('"').strip("'")
        if value and key not in os.environ:
            os.environ[key] = value


def get(name: str, default: str = "") -> str:
    return os.environ.get(name, default)


def normalise_database_url(url: str) -> str:
    """
    Accept the string as Neon (or any host) prints it. 'postgres://' is rewritten to 'postgresql://', and Neon
    hosts get sslmode=require when it is missing, because Neon refuses unencrypted connections.
    """
    from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

    url = url.strip()
    if url.startswith("postgres://"):
        url = "postgresql://" + url[len("postgres://"):]
    if not url.startswith("postgresql://"):
        raise SystemExit("[settings] DATABASE_URL must start with postgresql:// (copy it from Neon: Connect > connection string)")
    parts = urlsplit(url)
    if not parts.hostname:
        raise SystemExit("[settings] DATABASE_URL has no host name")
    query = dict(parse_qsl(parts.query))
    if parts.hostname.endswith(".neon.tech") and "sslmode" not in query:
        query["sslmode"] = "require"
    return urlunsplit(parts._replace(query=urlencode(query)))


def redact_database_url(url: str) -> str:
    """Safe to print or log: user and host only, never the password."""
    from urllib.parse import urlsplit

    p = urlsplit(url)
    port = f":{p.port}" if p.port else ""
    return f"postgresql://{p.username or ''}:***@{p.hostname}{port}{p.path}"


def database_url() -> str:
    """DATABASE_URL (e.g. Neon) if set, otherwise built from POSTGRES_* for the local docker database."""
    explicit = get("DATABASE_URL")
    if explicit:
        return normalise_database_url(explicit)
    from urllib.parse import quote

    user = get("POSTGRES_USER", "neurosense")
    password = require("POSTGRES_PASSWORD")
    db = get("POSTGRES_DB", "neurosense")
    port = get("POSTGRES_PORT", "5432")
    return f"postgresql://{quote(user, safe='')}:{quote(password, safe='')}@127.0.0.1:{port}/{db}"


DEFAULT_CORS_ORIGINS = (
    "http://localhost:5173", "http://127.0.0.1:5173",  # Vite dev server
    "http://localhost:8080", "http://127.0.0.1:8080",  # docker compose
)


def cors_origins() -> list[str]:
    """Browser origins allowed to call the API from another origin: CORS_ORIGINS (comma-separated) or local defaults."""
    raw = get("CORS_ORIGINS")
    origins = [o.strip().rstrip("/") for o in raw.split(",") if o.strip()] if raw else list(DEFAULT_CORS_ORIGINS)
    if "*" in origins:
        raise SystemExit("[settings] CORS_ORIGINS may not contain '*': list the exact origins of your front end")
    return origins


def is_production() -> bool:
    """APP_ENV=production: the server refuses to start with any setting that is only safe on a developer's machine."""
    return get("APP_ENV", "development").strip().lower() == "production"


def production_problems(env: dict[str, str] | None = None) -> list[str]:
    """Settings that must not reach a server real patients use. Empty list = safe to start."""
    e = os.environ if env is None else env
    val = lambda k, d="": (e.get(k) or d).strip().lower()  # noqa: E731
    problems = []
    if val("AUTH_MODE", "required") != "required":
        problems.append("AUTH_MODE must be 'required' (login is off: everyone would be an administrator)")
    if val("ALLOW_GUEST_LOGIN", "1") != "0":
        problems.append("ALLOW_GUEST_LOGIN must be 0 (the demo button logs anyone in without a password)")
    if val("COOKIE_SECURE") != "1":
        problems.append("COOKIE_SECURE must be 1 (the login cookie would travel over plain HTTP)")
    if val("REQUIRE_CONSENT", "1") == "0":
        problems.append("REQUIRE_CONSENT must not be 0 (health data would be processed without consent)")
    if val("ALLOW_VOICE_GENERATE") == "1":
        problems.append("ALLOW_VOICE_GENERATE must be off (bulk generation spends ElevenLabs credits)")
    return problems


def require(name: str) -> str:
    value = os.environ.get(name, "")
    if not value:
        raise SystemExit(f"[settings] {name} is not set. Add it to {ENV_PATH}")
    return value


load_env()
