"""Request ids, request logs, the 500 handler, browser error reports and Sentry scrubbing."""
from __future__ import annotations

import json

import pytest

pytest.importorskip("httpx")
from fastapi.testclient import TestClient

import observability
import server
import storage


@pytest.fixture()
def api(tmp_path, monkeypatch):
    monkeypatch.setattr(server, "store", storage.JsonStore(tmp_path / "data"))
    server.CLIENT_ERROR_LIMIT.reset()
    return TestClient(server.app, raise_server_exceptions=False)


def log_lines(capsys) -> list[dict]:
    out = []
    for line in capsys.readouterr().out.splitlines():
        try:
            out.append(json.loads(line))
        except ValueError:
            pass
    return out


def test_every_response_has_a_request_id_and_keeps_a_sane_incoming_one(api):
    r = api.get("/api/patient")
    assert len(r.headers["X-Request-ID"]) == 16
    assert api.get("/api/patient", headers={"X-Request-ID": "proxy-abc-12345"}).headers["X-Request-ID"] == "proxy-abc-12345"
    assert api.get("/api/patient", headers={"X-Request-ID": "bad id <script>"}).headers["X-Request-ID"] != "bad id <script>"


def test_one_log_line_per_api_request_without_ids_or_queries(api, capsys):
    api.get("/api/scan/does-not-exist?patient=secret-123", headers={"X-Patient-Id": "alice"})
    lines = [l for l in log_lines(capsys) if l["event"] == "request"]
    assert len(lines) == 1
    line = lines[0]
    assert line["route"] == "/api/scan/{scan_id}" and line["method"] == "GET" and line["status"] == 404
    assert "ms" in line and line["rid"]
    text = json.dumps(line)
    assert "alice" not in text and "secret-123" not in text and "does-not-exist" not in text


def test_an_unhandled_error_returns_its_request_id_and_is_logged(api, monkeypatch, capsys):
    def boom(*_a, **_k):
        raise RuntimeError("disk on fire")

    monkeypatch.setattr(server.store, "list_scans", boom)
    r = api.get("/api/scans")
    assert r.status_code == 500
    body = r.json()
    assert body["request_id"] == r.headers["X-Request-ID"] and "disk on fire" not in body["detail"]
    errors = [l for l in log_lines(capsys) if l["event"] == "server_error"]
    assert errors and errors[0]["rid"] == body["request_id"] and errors[0]["error"] == "RuntimeError"


def test_browser_errors_are_logged_and_rate_limited(api, capsys):
    report = {"kind": "error", "message": "x is undefined", "stack": "at Session.tsx:10", "path": "/session"}
    assert api.post("/api/client-error", json=report).status_code == 204
    logged = [l for l in log_lines(capsys) if l["event"] == "client_error"]
    assert logged and logged[0]["message"] == "x is undefined" and logged[0]["path"] == "/session"
    for _ in range(25):
        last = api.post("/api/client-error", json=report)
    assert last.status_code == 429


@pytest.mark.parametrize("bad", [
    {"kind": "error", "message": "x", "path": "/session?patient=alice"},   # no query strings
    {"kind": "nope", "message": "x"},
    {"kind": "error", "message": "x" * 501},
])
def test_browser_error_reports_are_validated(api, bad):
    assert api.post("/api/client-error", json=bad).status_code == 422


def test_browser_error_reports_are_not_in_the_audit_trail(api):
    api.post("/api/client-error", json={"kind": "error", "message": "x"})
    assert server.store.list_audit() == []


def test_audit_entries_carry_the_request_id(api):
    r = api.post("/api/patient", json={"name": "Asha"}, headers={"X-Patient-Id": "alice"})
    entry = server.store.list_audit("alice")[0]
    assert entry["detail"]["request_id"] == r.headers["X-Request-ID"]


def test_sentry_events_lose_everything_that_could_identify_someone():
    event = {
        "exception": {"values": [{"type": "RuntimeError"}]},
        "request": {"url": "/api/scans", "data": {"q": "secret"}, "cookies": {"nh": "t"}, "headers": {"X-Patient-Id": "alice"},
                    "query_string": "patient=alice", "env": {"REMOTE_ADDR": "1.2.3.4"}},
        "user": {"id": "u1", "email": "a@b.c"},
        "breadcrumbs": {"values": [{"message": "GET /api/patient"}]},
    }
    out = observability.scrub_event(event)
    assert out["exception"] and out["request"] == {"url": "/api/scans"}
    assert "user" not in out and "breadcrumbs" not in out


def test_sentry_stays_off_without_a_dsn(monkeypatch):
    monkeypatch.delenv("SENTRY_DSN", raising=False)
    assert observability.init_sentry() is False
