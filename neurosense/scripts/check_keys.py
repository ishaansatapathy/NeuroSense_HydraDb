"""
Check that each configured API key actually works. Never prints key values.

Usage:
    python scripts/check_keys.py
"""
from __future__ import annotations

import json
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import settings  # noqa: E402


def check_kaggle() -> str:
    if not settings.get("KAGGLE_API_TOKEN"):
        return "not set"
    from kaggle.api.kaggle_api_extended import KaggleApi

    api = KaggleApi()
    api.authenticate()
    slug = settings.get("KAGGLE_DATASET", settings.DEFAULT_KAGGLE_DATASET)
    api.dataset_list_files(slug)
    return f"ok (dataset {slug} reachable)"


def check_openai() -> str:
    if not settings.get("OPENAI_API_KEY"):
        return "not set"
    from openai import OpenAI

    ids = {m.id for m in OpenAI().models.list()}
    model = settings.get("OPENAI_MODEL")
    if not model:
        return "ok (OPENAI_MODEL not set yet)"
    return f"ok (model {model} available)" if model in ids else f"key ok, but model '{model}' not available to this key"


def check_elevenlabs() -> str:
    key = settings.get("ELEVENLABS_API_KEY")
    if not key:
        return "not set"
    req = urllib.request.Request("https://api.elevenlabs.io/v1/user", headers={"xi-api-key": key})
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            json.load(resp)
    except urllib.error.HTTPError as e:
        # Restricted keys can lack account-read permission yet still generate speech.
        if e.code == 401:
            return "set (key can't read account info — likely restricted; speech may still work)"
        raise
    return "ok"


def check_hf() -> str:
    token = settings.get("HF_TOKEN")
    if not token:
        return "not set"
    from huggingface_hub import HfApi

    user = HfApi().whoami(token=token)
    return f"ok (user {user.get('name', '?')})"


def check_postgres() -> str:
    if not (settings.get("DATABASE_URL") or settings.get("POSTGRES_PASSWORD")):
        return "not set"
    import psycopg
    from psycopg.conninfo import conninfo_to_dict

    url = settings.database_url()
    target = settings.redact_database_url(url)
    last: Exception | None = None
    # A Neon database that has gone idle needs a few seconds to wake, so the first attempt may time out.
    for attempt in range(2):
        try:
            with psycopg.connect(url, connect_timeout=20) as conn:
                version = conn.execute("select version()").fetchone()[0]
            return f"ok ({version.split(',')[0]} at {conninfo_to_dict(url).get('host')})"
        except psycopg.OperationalError as e:
            last = e
            if "password authentication failed" in str(e):
                break  # retrying cannot fix a wrong password
            time.sleep(3)
    msg = " ".join(str(last).split())[:160]
    hint = " (wrong user or password in DATABASE_URL)" if "authentication failed" in msg else ""
    raise RuntimeError(f"cannot connect to {target}: {msg}{hint}")


def main() -> None:
    checks = {
        "Kaggle": check_kaggle,
        "OpenAI": check_openai,
        "ElevenLabs": check_elevenlabs,
        "Hugging Face": check_hf,
        "PostgreSQL": check_postgres,
    }
    failed = False
    for name, fn in checks.items():
        try:
            status = fn()
        except urllib.error.HTTPError as e:
            status, failed = f"FAILED (HTTP {e.code})", True
        except Exception as e:
            status, failed = f"FAILED ({type(e).__name__}: {str(e)[:120]})", True
        print(f"{name:<13} {status}")
    aws = all(settings.get(k) for k in ("AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY", "S3_BUCKET"))
    print(f"{'AWS S3':<13} {'set (checked later)' if aws else 'not set (later)'}")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
