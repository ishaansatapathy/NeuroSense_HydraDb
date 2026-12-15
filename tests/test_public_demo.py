from fastapi.testclient import TestClient

from rehab import public_demo
from rehab.app import app


def test_public_demo_serves_only_the_demo_patient(monkeypatch):
    monkeypatch.setenv("PUBLIC_DEMO", "1")
    c = TestClient(app)  # no "with": startup (HydraDB, models) is not needed
    assert [p["id"] for p in c.get("/api/patients").json()] == ["demo"]
    assert c.get("/api/patients/demo").status_code == 200
    for method, path in [("GET", "/api/patients/case_a"), ("POST", "/api/patients/case_a/plan"), ("POST", "/api/ocr"),
                         ("POST", "/api/patients/case_a/ask"), ("POST", "/api/patients/x/reports"), ("GET", "/docs"),
                         ("POST", "/api/patients/demo/ingest"), ("DELETE", "/api/patients/demo/graph"), ("POST", "/api/kb/build")]:
        assert c.request(method, path).status_code == 403, path


def test_question_cap():
    public_demo._asks.clear()
    assert [public_demo.ask_ok(0, 2) for _ in range(3)] == [True, True, False]
    assert public_demo.ask_ok(3601, 2)
    public_demo._asks.clear()
