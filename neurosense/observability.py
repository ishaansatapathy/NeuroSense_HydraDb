"""
Operations visibility without sending patient data anywhere:

  - a request id per API call (kept from X-Request-ID when the proxy set a sane one), returned in the response header
    and in every error, so a user's "it failed" can be matched to one log line;
  - one JSON log line per API request on stdout: route template, status, duration, role. No patient ids, no bodies,
    no query strings (they can hold ids);
  - error reports: server exceptions with their traceback, and browser errors posted to /api/client-error;
  - optional Sentry: only when SENTRY_DSN is set and sentry-sdk is installed, with request bodies, cookies, headers,
    query strings and user details stripped before anything leaves the server.

Docker and most hosts collect stdout, so the JSON lines can go to any log service as they are.
"""
from __future__ import annotations

import json
import re
import sys
import traceback
import uuid
from datetime import datetime, timezone
from typing import Any

import settings

REQUEST_ID_RE = re.compile(r"^[A-Za-z0-9_.-]{8,64}$")


def request_id(incoming: str | None) -> str:
    """The proxy's id when it is a plain token, otherwise a new one."""
    return incoming if incoming and REQUEST_ID_RE.match(incoming) else uuid.uuid4().hex[:16]


def log(event: str, **fields: Any) -> None:
    """One JSON line on stdout. Never pass request bodies or patient identifiers here."""
    line = {"t": datetime.now(timezone.utc).isoformat(timespec="milliseconds"), "event": event, **fields}
    print(json.dumps(line, default=str, ensure_ascii=False), flush=True)


def log_exception(rid: str, route: str, exc: BaseException) -> None:
    log("server_error", rid=rid, route=route, error=type(exc).__name__, message=str(exc)[:300])
    traceback.print_exception(exc, file=sys.stderr)


def scrub_event(event: dict[str, Any], _hint: Any = None) -> dict[str, Any]:
    """Sentry before_send: keep the error and stack, drop everything that could identify a patient or a login."""
    req = event.get("request")
    if isinstance(req, dict):
        for key in ("data", "cookies", "headers", "query_string", "env"):
            req.pop(key, None)
    event.pop("user", None)
    event.pop("breadcrumbs", None)
    return event


def init_sentry() -> bool:
    dsn = settings.get("SENTRY_DSN")
    if not dsn:
        return False
    try:
        import sentry_sdk
    except ImportError:
        log("sentry_unavailable", reason="SENTRY_DSN is set but sentry-sdk is not installed")
        return False
    sentry_sdk.init(
        dsn=dsn,
        environment=settings.get("APP_ENV", "development"),
        release=settings.get("APP_VERSION") or None,
        send_default_pii=False,
        traces_sample_rate=float(settings.get("SENTRY_TRACES_SAMPLE_RATE", "0") or 0),
        before_send=scrub_event,
    )
    log("sentry_enabled")
    return True
