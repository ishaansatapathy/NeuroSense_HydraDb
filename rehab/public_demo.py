"""
Public demo guard, on when PUBLIC_DEMO=1: only the synthetic demo patient can be read, nothing can be written, and
paid questions are capped. It is an allowlist, so a route added later stays closed until it is named here.
"""
from __future__ import annotations

import os
import time
from collections import deque

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

ASK = "/api/patients/demo/ask"
ALLOWED = {("GET", "/"), ("GET", "/api/patients"), ("GET", "/api/patients/demo"), ("GET", "/api/kb"),
           ("POST", "/api/patients/demo/plan"), ("POST", ASK)}
_asks: deque[float] = deque()


def enabled() -> bool:
    return os.environ.get("PUBLIC_DEMO") == "1"


def allowed(method: str, path: str) -> bool:
    method = "GET" if method == "HEAD" else method
    return (method, path) in ALLOWED or (method == "GET" and path.startswith("/static/"))


def ask_ok(now: float, per_hour: int) -> bool:
    """One shared cap for all visitors: behind a tunnel every client has the same address."""
    while _asks and now - _asks[0] > 3600:
        _asks.popleft()
    if len(_asks) >= per_hour:
        return False
    _asks.append(now)
    return True


def install(app: FastAPI) -> None:
    @app.middleware("http")
    async def guard(request: Request, call_next):
        if enabled():
            path = request.url.path
            if not allowed(request.method, path):
                return JSONResponse({"detail": "Not available in the public demo."}, status_code=403)
            if path == ASK and not ask_ok(time.time(), int(os.environ.get("DEMO_ASKS_PER_HOUR", "60"))):
                return JSONResponse({"detail": "The demo's question limit for this hour is reached."}, status_code=429)
        return await call_next(request)
