"""Login and access control (plan task 29), with login enforced exactly as on a real server."""
from __future__ import annotations

import io
from datetime import datetime, timedelta, timezone

import pytest

pytest.importorskip("httpx")
from fastapi.testclient import TestClient
from PIL import Image
from starlette.websockets import WebSocketDisconnect

import auth
import server
import storage

pytestmark = pytest.mark.auth
PW = "correct horse battery"


@pytest.fixture()
def store(tmp_path, monkeypatch):
    s = storage.JsonStore(tmp_path / "data")
    monkeypatch.setattr(server, "store", s)
    monkeypatch.setattr(server, "SCANS_DIR", tmp_path / "images")
    monkeypatch.setattr(server, "BASE_DIR", tmp_path)
    (tmp_path / "images").mkdir()
    monkeypatch.setattr(server, "_classify_scan", lambda _p: {"predicted_class": "Normal", "confidence": 0.9, "classification": {"prediction": "Normal", "confidence": 0.9}})
    return s


@pytest.fixture()
def people(store):
    """An admin, two therapists, and two patients (one per therapist) with their own logins."""
    admin = auth.create_account(store, "admin@x.org", PW, "admin", "Admin")
    t1 = auth.create_account(store, "t1@x.org", PW, "therapist", "T One")
    t2 = auth.create_account(store, "t2@x.org", PW, "therapist", "T Two")
    for pid, t in (("p1", t1), ("p2", t2)):
        store.save_patient(pid, {"name": pid.upper()})
        store.set_patient_therapist(pid, t["id"])
        auth.create_account(store, f"{pid}@x.org", PW, "patient", pid.upper(), pid)
    return {"admin": admin, "t1": t1, "t2": t2}


def client_for(email: str | None = None, password: str = PW) -> TestClient:
    c = TestClient(server.app)
    if email:
        r = c.post("/api/auth/login", json={"email": email, "password": password})
        assert r.status_code == 200, r.text
    return c


# ---- passwords ------------------------------------------------------------------------------------
def test_hashes_are_salted_and_verifiable():
    a, b = auth.hash_password(PW), auth.hash_password(PW)
    assert a != b and a.startswith("scrypt$") and PW not in a
    assert auth.verify_password(PW, a) and not auth.verify_password(PW + "!", a)


@pytest.mark.parametrize("stored", ["", "nonsense", "bcrypt$1$2$3$4$5", "scrypt$x$8$1$AAAA$BBBB", "scrypt$16384$8$1$!!$!!"])
def test_malformed_hashes_never_verify_or_crash(stored):
    assert auth.verify_password(PW, stored) is False


@pytest.mark.parametrize("pw, ok", [("short", False), ("a" * 12, False), ("x" * 201, False), ("a@b.org.aaaa", None), (PW, True)])
def test_password_rules(pw, ok):
    problem = auth.password_problem(pw, "a@b.org.aaaa")
    if ok is True:
        assert problem is None
    else:
        assert problem


def test_an_unknown_email_costs_the_same_password_check(store, monkeypatch):
    calls = []
    real = auth.verify_password
    monkeypatch.setattr(auth, "verify_password", lambda p, h: calls.append(h) or real(p, h))
    assert auth.login(store, "nobody@x.org", PW) is None
    assert len(calls) == 1  # verified against a dummy hash, so timing does not reveal whether the account exists


# ---- logging in and out ---------------------------------------------------------------------------
def test_data_endpoints_require_login(store):
    c = client_for()
    for method, path in [("get", "/api/scans"), ("get", "/api/sessions"), ("get", "/api/patient"), ("get", "/api/report/pdf"),
                         ("get", "/api/rehab/progress"), ("get", "/api/scan/latest-analysis"), ("post", "/api/rehab/recommend"),
                         ("post", "/api/voice/tts"), ("post", "/api/session/start"), ("get", "/api/patients"), ("get", "/api/auth/me"),
                         ("get", "/api/hand/reference"), ("put", "/api/hand/reference"),
                         ("get", "/api/patient/progress-state"), ("put", "/api/patient/progress-state")]:
        r = getattr(c, method)(path, json={}) if method in ("post", "put") else c.get(path)
        assert r.status_code == 401, f"{method} {path} -> {r.status_code}"
    assert c.post("/api/scan/upload", files={"file": ("s.png", b"x", "image/png")}).status_code == 401
    assert c.get("/api/health").status_code == 200


def test_login_sets_a_safe_cookie_and_identifies_the_user(people):
    c = TestClient(server.app)
    r = c.post("/api/auth/login", json={"email": "  T1@X.org ", "password": PW})
    assert r.status_code == 200 and r.json()["user"]["role"] == "therapist" and "password_hash" not in r.text
    cookie = r.headers["set-cookie"].lower()
    for flag in ("httponly", "samesite=strict", "path=/", "max-age=43200"):
        assert flag in cookie
    assert "secure" not in cookie
    assert c.get("/api/auth/me").json()["user"]["email"] == "t1@x.org"


def test_guest_login_needs_no_password_and_has_patient_only_access(store):
    c = TestClient(server.app)
    r = c.post("/api/auth/guest")
    assert r.status_code == 200
    assert r.json()["user"] == server.GUEST_USER.public()
    assert "httponly" in r.headers["set-cookie"].lower()
    assert c.get("/api/auth/me").json()["user"]["id"] == "guest"
    assert c.get("/api/admin/users").status_code == 403


def test_guest_login_can_be_disabled(store, monkeypatch):
    monkeypatch.setattr(server, "ALLOW_GUEST_LOGIN", False)
    assert TestClient(server.app).post("/api/auth/guest").status_code == 403


def test_cookie_is_secure_when_configured(people, monkeypatch):
    monkeypatch.setattr(server, "COOKIE_SECURE", True)
    r = TestClient(server.app).post("/api/auth/login", json={"email": "t1@x.org", "password": PW})
    assert "secure" in r.headers["set-cookie"].lower()


def test_wrong_password_and_unknown_email_look_the_same(people):
    c = TestClient(server.app)
    a = c.post("/api/auth/login", json={"email": "t1@x.org", "password": "wrong password!"})
    b = c.post("/api/auth/login", json={"email": "ghost@x.org", "password": "wrong password!"})
    assert a.status_code == b.status_code == 401 and a.json() == b.json()
    assert "set-cookie" not in a.headers


def test_password_guessing_is_rate_limited(people):
    c = TestClient(server.app)
    codes = [c.post("/api/auth/login", json={"email": "t1@x.org", "password": f"guess-{i}-xxxx"}).status_code for i in range(9)]
    assert codes[:8] == [401] * 8 and codes[8] == 429
    assert c.post("/api/auth/login", json={"email": "t1@x.org", "password": PW}).status_code == 429  # even the right one, for now


def test_logout_ends_the_session_immediately(people):
    c = client_for("t1@x.org")
    token = c.cookies.get(auth.COOKIE_NAME)
    assert c.get("/api/auth/me").status_code == 200  # also warms the cache
    assert c.post("/api/auth/logout").status_code == 200
    assert c.get("/api/auth/me").status_code == 401
    stale = TestClient(server.app)
    stale.cookies.set(auth.COOKIE_NAME, token)
    assert stale.get("/api/auth/me").status_code == 401


@pytest.mark.parametrize("token", ["", "garbage", "x" * 5000, "a.b.c"])
def test_forged_tokens_are_rejected(people, token):
    c = TestClient(server.app)
    c.cookies.set(auth.COOKIE_NAME, token)
    assert c.get("/api/auth/me").status_code == 401


def test_expired_sessions_are_rejected(people, store):
    store.create_auth_session(auth.token_hash("old-token"), people["t1"]["id"], datetime.now(timezone.utc) - timedelta(minutes=1))
    c = TestClient(server.app)
    c.cookies.set(auth.COOKIE_NAME, "old-token")
    assert c.get("/api/auth/me").status_code == 401


def test_changing_the_password_logs_out_everywhere(people):
    phone, laptop = client_for("t1@x.org"), client_for("t1@x.org")
    assert laptop.post("/api/auth/change-password", json={"current_password": "nope nope nope", "new_password": "new secret pass 1"}).status_code == 400
    assert laptop.post("/api/auth/change-password", json={"current_password": PW, "new_password": "short"}).status_code == 400
    assert laptop.post("/api/auth/change-password", json={"current_password": PW, "new_password": "new secret pass 1"}).json()["relogin"] is True
    assert phone.get("/api/auth/me").status_code == 401 and laptop.get("/api/auth/me").status_code == 401
    assert TestClient(server.app).post("/api/auth/login", json={"email": "t1@x.org", "password": PW}).status_code == 401
    client_for("t1@x.org", "new secret pass 1")


# ---- who sees what --------------------------------------------------------------------------------
def test_a_patient_only_ever_sees_their_own_record(people):
    p1 = client_for("p1@x.org")
    assert p1.get("/api/patient").json()["name"] == "P1"
    assert p1.get("/api/patient", headers={"X-Patient-Id": "p2"}).json()["name"] == "P1"  # header ignored for patients
    sid = p1.post("/api/session/start", json={"exercises": ["fist"]}, headers={"X-Patient-Id": "p2"}).json()["session_id"]
    assert client_for("p2@x.org").get(f"/api/session/{sid}").status_code == 404
    for path in ("/api/patients", "/api/admin/users"):
        assert p1.get(path).status_code == 403


def test_a_therapist_reaches_only_their_patients(people):
    t1 = client_for("t1@x.org")
    assert t1.get("/api/patient", headers={"X-Patient-Id": "p1"}).json()["name"] == "P1"
    for pid in ("p2", "default", "nobody"):
        assert t1.get("/api/patient", headers={"X-Patient-Id": pid}).status_code == 403
    assert [p["id"] for p in t1.get("/api/patients").json()] == ["p1"]
    assert t1.get("/api/report/pdf", headers={"X-Patient-Id": "p2"}).status_code == 403
    assert t1.get("/api/admin/users").status_code == 403
    assert t1.post("/api/patients/p2/therapist", json={"therapist_id": people["t1"]["id"]}).status_code == 403


def test_an_admin_reaches_everyone_and_manages_accounts(people):
    admin = client_for("admin@x.org")
    assert admin.get("/api/patient", headers={"X-Patient-Id": "p2"}).json()["name"] == "P2"
    users = admin.get("/api/admin/users").json()
    assert {u["email"] for u in users} >= {"admin@x.org", "t1@x.org", "p1@x.org"} and "password_hash" not in str(users)
    assert admin.post("/api/admin/users", json={"email": "t3@x.org", "password": PW, "role": "therapist"}).status_code == 201
    assert admin.post("/api/admin/users", json={"email": "t3@x.org", "password": PW}).status_code == 409
    assert admin.post("/api/admin/users", json={"email": "t4@x.org", "password": "weak"}).status_code == 400
    assert admin.post("/api/admin/users", json={"email": "t5@x.org", "password": PW, "role": "patient"}).status_code == 422
    # reassigning a patient takes effect at once, despite the access cache
    t1 = client_for("t1@x.org")
    assert t1.get("/api/patient", headers={"X-Patient-Id": "p2"}).status_code == 403
    assert admin.post("/api/patients/p2/therapist", json={"therapist_id": people["t1"]["id"]}).status_code == 200
    assert t1.get("/api/patient", headers={"X-Patient-Id": "p2"}).status_code == 200


def test_a_therapist_creates_a_patient_with_a_login(people, store):
    t1 = client_for("t1@x.org")
    body = {"patient_id": "asha-01", "name": "Asha", "age": 61, "login_email": "asha@x.org", "login_password": "asha secret 123"}
    r = t1.post("/api/patients", json=body)
    assert r.status_code == 201 and r.json()["patient"]["therapist_id"] == people["t1"]["id"] and r.json()["login"]["role"] == "patient"
    assert t1.post("/api/patients", json=body).status_code == 409  # cannot take over an existing id
    asha = client_for("asha@x.org", "asha secret 123")
    assert asha.get("/api/patient").json()["name"] == "Asha"
    assert client_for("t2@x.org").get("/api/patient", headers={"X-Patient-Id": "asha-01"}).status_code == 403


@pytest.mark.parametrize("extra, code", [
    ({"login_email": "x@x.org"}, 400),                                    # email without password
    ({"login_email": "x@x.org", "login_password": "weak"}, 400),          # weak password
    ({"login_email": "not-an-email", "login_password": PW}, 400),
    ({"login_email": "t2@x.org", "login_password": PW}, 409),             # email already taken
])
def test_a_bad_patient_login_creates_nothing(people, store, extra, code):
    r = client_for("t1@x.org").post("/api/patients", json={"patient_id": "half-made", **extra})
    assert r.status_code == code and not store.patient_exists("half-made")


def test_an_admin_cannot_assign_a_patient_to_a_non_therapist(people):
    admin = client_for("admin@x.org")
    assert admin.post("/api/patients", json={"patient_id": "z1", "therapist_id": people["admin"]["id"]}).status_code == 400
    assert admin.post("/api/patients/p1/therapist", json={"therapist_id": "nope"}).status_code == 400


def test_uploads_and_reports_follow_the_same_rules(people):
    t1 = client_for("t1@x.org")
    buf = io.BytesIO()
    Image.new("L", (32, 32)).save(buf, "PNG")
    files = {"file": ("s.png", buf.getvalue(), "image/png")}
    assert t1.post("/api/scan/upload", files=files, headers={"X-Patient-Id": "p1"}).status_code == 200
    assert t1.post("/api/scan/upload", files=files, headers={"X-Patient-Id": "p2"}).status_code == 403
    assert client_for("p1@x.org").get("/api/scans").json()[0]["filename"] == "s.png"
    assert client_for("p2@x.org").get("/api/scans").json() == []


def test_websocket_needs_a_login_and_the_right_patient(people):
    p1 = client_for("p1@x.org")
    sid = p1.post("/api/session/start", json={"exercises": ["fist"]}).json()["session_id"]
    with pytest.raises(WebSocketDisconnect):
        with TestClient(server.app).websocket_connect(f"/ws/session/{sid}"):
            pass
    with pytest.raises(WebSocketDisconnect):
        with client_for("p2@x.org").websocket_connect(f"/ws/session/{sid}"):
            pass
    with p1.websocket_connect(f"/ws/session/{sid}") as ws:
        ws.send_json({"score": 1})


# ---- first admin ----------------------------------------------------------------------------------
def test_the_first_admin_comes_from_the_command_line(store, monkeypatch, capsys):
    import importlib.util
    from pathlib import Path

    spec = importlib.util.spec_from_file_location("create_admin", Path(__file__).resolve().parents[1] / "scripts" / "create_admin.py")
    script = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(script)
    monkeypatch.setattr(script.storage, "make_store", lambda: store)
    monkeypatch.setattr(script.sys, "stdin", io.StringIO(PW + "\n"))
    assert script.main(["--email", "Boss@X.org", "--password-stdin"]) == 0
    assert store.get_user_by_email("boss@x.org")["role"] == "admin"
    monkeypatch.setattr(script.sys, "stdin", io.StringIO(PW + "\n"))
    assert script.main(["--email", "boss@x.org", "--password-stdin"]) == 1  # already exists
    monkeypatch.setattr(script.sys, "stdin", io.StringIO("weak\n"))
    assert script.main(["--email", "b2@x.org", "--password-stdin"]) == 1
    assert "Not created" in capsys.readouterr().out


def test_there_is_no_way_to_become_admin_over_http(store):
    c = TestClient(server.app)
    assert c.post("/api/auth/signup", json={"email": "me@x.org", "password": PW, "role": "admin"}).status_code == 422
    assert c.post("/api/admin/users", json={"email": "me@x.org", "password": PW, "role": "admin"}).status_code == 401
    assert store.get_user_by_email("me@x.org") is None


# ---- self sign-up -----------------------------------------------------------------------------------------
def test_patient_signup_creates_a_record_and_logs_in(store):
    c = TestClient(server.app)
    r = c.post("/api/auth/signup", json={"email": " Asha@X.org ", "password": PW, "display_name": "Asha"})
    assert r.status_code == 201 and r.json()["user"]["role"] == "patient" and "httponly" in r.headers["set-cookie"].lower()
    pid = r.json()["user"]["patient_id"]
    assert pid.startswith("p-") and store.patient_exists(pid) and store.get_patient(pid)["name"] == "Asha"
    assert c.get("/api/patient").json()["name"] == "Asha"            # logged in, sees own record
    assert c.get("/api/patients").status_code == 403                  # but nobody else's
    assert c.post("/api/auth/signup", json={"email": "asha@x.org", "password": PW}).status_code == 409


def test_therapist_signup_starts_with_no_patients(store):
    c = TestClient(server.app)
    r = c.post("/api/auth/signup", json={"email": "t9@x.org", "password": PW, "role": "therapist", "display_name": "Dr Nine"})
    assert r.status_code == 201 and r.json()["user"]["role"] == "therapist"
    assert c.get("/api/patients").json() == []
    assert c.post("/api/patients", json={"patient_id": "new-1", "name": "New"}).status_code == 201
    assert [p["id"] for p in c.get("/api/patients").json()] == ["new-1"]


@pytest.mark.parametrize("body, code", [
    ({"email": "bad", "password": PW}, 400), ({"email": "a@x.org", "password": "short"}, 400),
    ({"email": "a@x.org", "password": PW, "role": "superuser"}, 422),
])
def test_bad_signups_create_nothing(store, body, code):
    assert TestClient(server.app).post("/api/auth/signup", json=body).status_code == code
    assert store.list_users() == [] and store.list_patients_for(None) == []


def test_signup_is_rate_limited_and_can_be_disabled(store, monkeypatch):
    c = TestClient(server.app)
    codes = [c.post("/api/auth/signup", json={"email": f"u{i}@x.org", "password": PW}).status_code for i in range(11)]
    assert codes[:10] == [201] * 10 and codes[10] == 429
    monkeypatch.setattr(server, "ALLOW_SIGNUP", False)
    server.SIGNUP_LIMIT.reset()
    assert c.post("/api/auth/signup", json={"email": "z@x.org", "password": PW}).status_code == 403
