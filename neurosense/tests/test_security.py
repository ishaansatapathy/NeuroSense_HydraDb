"""Security fixes (plan task 35): CORS allow-list, caching, path traversal, paid-API abuse, WebSocket origin."""
from __future__ import annotations

import io
import json
import urllib.error
import urllib.request

import pytest

pytest.importorskip("httpx")
from fastapi.testclient import TestClient
from PIL import Image
from starlette.websockets import WebSocketDisconnect

import server
import settings
import storage
import voice_feedback

EVIL = "https://evil.example"
GOOD = "http://localhost:5173"
H = {"X-Patient-Id": "alice"}


@pytest.fixture()
def api(tmp_path, monkeypatch):
    monkeypatch.setattr(server, "store", storage.JsonStore(tmp_path / "data"))
    monkeypatch.setattr(server, "SCANS_DIR", tmp_path / "images")
    monkeypatch.setattr(server, "VOICE_DIR", tmp_path / "voice")
    monkeypatch.setattr(server, "BASE_DIR", tmp_path)
    (tmp_path / "images").mkdir()
    (tmp_path / "voice").mkdir()
    monkeypatch.setattr(server, "_classify_scan", lambda _p: {"predicted_class": "Normal", "confidence": 0.9, "classification": {"prediction": "Normal", "confidence": 0.9}})
    monkeypatch.setattr(server, "UPLOAD_LIMIT", server.RateLimiter(30, 60))
    monkeypatch.setattr(server, "TTS_LIMIT", server.RateLimiter(40, 600))
    return TestClient(server.app)


# ---- CORS -----------------------------------------------------------------------------------------
def test_other_websites_cannot_read_the_api(api):
    r = api.get("/api/scans", headers={**H, "Origin": EVIL})
    assert "access-control-allow-origin" not in r.headers
    pre = api.options("/api/scans", headers={"Origin": EVIL, "Access-Control-Request-Method": "GET", "Access-Control-Request-Headers": "x-patient-id"})
    assert pre.headers.get("access-control-allow-origin") != EVIL


def test_the_app_origin_is_allowed_without_credentials(api):
    pre = api.options("/api/scans", headers={"Origin": GOOD, "Access-Control-Request-Method": "GET", "Access-Control-Request-Headers": "x-patient-id"})
    assert pre.headers["access-control-allow-origin"] == GOOD
    assert "x-patient-id" in pre.headers["access-control-allow-headers"].lower()
    assert "access-control-allow-credentials" not in pre.headers


def test_cors_origins_are_read_from_settings(monkeypatch):
    monkeypatch.setenv("CORS_ORIGINS", "https://app.example.com/, https://other.example ")
    assert settings.cors_origins() == ["https://app.example.com", "https://other.example"]
    monkeypatch.setenv("CORS_ORIGINS", "https://a.example,*")
    with pytest.raises(SystemExit):
        settings.cors_origins()
    monkeypatch.delenv("CORS_ORIGINS")
    assert "http://localhost:5173" in settings.cors_origins()


# ---- caching and headers --------------------------------------------------------------------------
@pytest.mark.parametrize("path", ["/api/scans", "/api/sessions", "/api/patient", "/api/rehab/progress", "/api/scan/latest-analysis"])
def test_patient_data_is_never_cached(api, path):
    r = api.get(path, headers=H)
    assert r.headers["cache-control"] == "no-store" and r.headers["x-content-type-options"] == "nosniff"


def test_health_does_not_reveal_server_paths(api):
    body = api.get("/api/health").json()
    assert "voice_dir" not in body and ":\\" not in str(body) and "/home/" not in str(body)


# ---- voice ----------------------------------------------------------------------------------------
@pytest.mark.parametrize("key", ["..%5Cserver", "..%5C..%5Cserver", "..%5Cx", "a.b", "a%20b", "x" * 65])
def test_voice_files_cannot_be_read_outside_the_voice_folder(api, tmp_path, key):
    (tmp_path / "server.mp3").write_bytes(b"secret")
    r = api.get(f"/api/voice/play/{key}")
    assert r.status_code == 404 and r.json()["detail"] == "Voice file not found"  # and the key is not echoed back


def test_a_real_cached_voice_file_is_served(api, tmp_path):
    (tmp_path / "voice" / "open_hand.mp3").write_bytes(b"ID3audio")
    r = api.get("/api/voice/play/open_hand")
    assert r.status_code == 200 and r.content == b"ID3audio"


def test_bulk_voice_generation_is_off_by_default(api, monkeypatch):
    monkeypatch.delenv("ALLOW_VOICE_GENERATE", raising=False)
    assert api.post("/api/voice/generate").status_code == 403
    monkeypatch.setenv("ALLOW_VOICE_GENERATE", "1")
    monkeypatch.setattr(voice_feedback.VoiceFeedback, "generate_all", lambda self: {"a": True})
    assert api.post("/api/voice/generate").json()["generated"] == 1


class _Audio:
    def __init__(self, data: bytes = b"ID3fake") -> None:
        self.data = data

    def read(self) -> bytes:
        return self.data

    def __enter__(self):
        return self

    def __exit__(self, *a) -> None:
        pass


@pytest.fixture()
def tts(api, monkeypatch):
    calls: list[str] = []
    monkeypatch.setattr(voice_feedback, "_load_api_key", lambda: "test-key")

    def fake_urlopen(req, timeout=0):
        calls.append(req.full_url)
        bodies.append(json.loads(req.data))
        return _Audio()

    bodies: list[dict] = []
    api.tts_bodies = bodies

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    return api, calls


@pytest.mark.parametrize("lang", ["en; rm -rf /", "../..", "e", "english-language", ""])
def test_tts_language_codes_are_validated(tts, lang):
    api, _ = tts
    assert api.post("/api/voice/tts", json={"text": "hi", "lang": lang}).status_code == 422


@pytest.mark.parametrize("lang", ["en", "hi", "zh-CN", "pt-BR"])
def test_valid_language_codes_pass(tts, lang):
    api, _ = tts
    assert api.post("/api/voice/tts", json={"text": "hello", "lang": lang}).status_code == 200


@pytest.mark.parametrize("lang, code", [("ta", "ta"), ("bn", "bn"), ("zh-CN", "zh"), ("ur", "ur")])
def test_tts_uses_eleven_v3_and_names_the_language(tts, lang, code):
    api, _ = tts
    assert api.post("/api/voice/tts", json={"text": "நன்று", "lang": lang}).status_code == 200
    assert api.tts_bodies[-1] == {"text": "நன்று", "model_id": "eleven_v3", "language_code": code}


def test_paid_synthesis_is_rate_limited_but_cached_phrases_are_free(tts, monkeypatch):
    api, calls = tts
    monkeypatch.setattr(server, "TTS_LIMIT", server.RateLimiter(2, 600))
    assert api.post("/api/voice/tts", json={"text": "one", "lang": "en"}).status_code == 200
    assert api.post("/api/voice/tts", json={"text": "two", "lang": "en"}).status_code == 200
    blocked = api.post("/api/voice/tts", json={"text": "three", "lang": "en"})
    assert blocked.status_code == 429 and int(blocked.headers["retry-after"]) > 0
    for _ in range(5):  # already synthesised: served from disk, no new paid call, not limited
        assert api.post("/api/voice/tts", json={"text": "one", "lang": "en"}).status_code == 200
    assert len(calls) == 2


def test_voice_service_errors_do_not_leak_details(tts, monkeypatch):
    api, _ = tts

    def broken(req, timeout=0):
        raise urllib.error.URLError("connect to 10.0.0.5 failed with key test-key")

    monkeypatch.setattr(urllib.request, "urlopen", broken)
    r = api.post("/api/voice/tts", json={"text": "new phrase", "lang": "en"})
    assert r.status_code == 502 and r.json()["detail"] == "Voice service unavailable"


# ---- uploads --------------------------------------------------------------------------------------
def _png() -> bytes:
    buf = io.BytesIO()
    Image.new("L", (32, 32)).save(buf, "PNG")
    return buf.getvalue()


def test_scan_uploads_are_rate_limited(api, monkeypatch):
    monkeypatch.setattr(server, "UPLOAD_LIMIT", server.RateLimiter(2, 60))
    codes = [api.post("/api/scan/upload", files={"file": ("s.png", _png(), "image/png")}, headers=H).status_code for _ in range(3)]
    assert codes == [200, 200, 429]


def test_rate_limit_window_slides(monkeypatch):
    clock = [1000.0]
    monkeypatch.setattr(server.time, "monotonic", lambda: clock[0])
    lim = server.RateLimiter(2, 10)
    lim.check("a")
    lim.check("a")
    with pytest.raises(server.HTTPException) as e:
        lim.check("a")
    assert e.value.status_code == 429
    lim.check("b")  # other clients are unaffected
    clock[0] += 11
    lim.check("a")  # the window has moved on


# ---- websocket origin -----------------------------------------------------------------------------
def test_websocket_refuses_other_websites(api):
    sid = api.post("/api/session/start", json={"exercises": ["fist"]}, headers=H).json()["session_id"]
    with pytest.raises(WebSocketDisconnect):
        with api.websocket_connect(f"/ws/session/{sid}?patient_id=alice", headers={"Origin": EVIL}):
            pass
    for origin in (GOOD, "http://testserver"):  # an allowed origin, and the same origin
        with api.websocket_connect(f"/ws/session/{sid}?patient_id=alice", headers={"Origin": origin}) as ws:
            ws.send_json({"score": 1})
