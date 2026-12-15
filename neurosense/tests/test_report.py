"""Therapist PDF report: content, hostile input, empty data, size limits, and the HTTP endpoint."""
from __future__ import annotations

import io
import time
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import pytest
from PIL import Image

pypdf = pytest.importorskip("pypdf")

import report_pdf

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "data" / "processed" / "stroke_ct" / "manifest.csv"


def text_of(pdf: bytes) -> str:
    reader = pypdf.PdfReader(io.BytesIO(pdf))
    return "\n".join(page.extract_text() for page in reader.pages)


def pages_of(pdf: bytes) -> int:
    return len(pypdf.PdfReader(io.BytesIO(pdf)).pages)


def session(i: int = 0, **kw) -> dict:
    return {"session_id": f"s{i}", "started_at": f"2026-10-{(i % 28) + 1:02d}T10:00:00+00:00", "avg_match": 0.5, "avg_frustration": 0.25,
            "score": 4, "exercises_completed": 3, "difficulty": "easy", **kw}


def build(**kw) -> bytes:
    return report_pdf.build_report({"patient_id": "p1", "generated_at": datetime(2026, 11, 2, 9, 0, tzinfo=timezone.utc), **kw})


# ---- content --------------------------------------------------------------------------------------
def test_a_complete_report_contains_the_expected_sections():
    pdf = build(
        profile={"name": "Asha Rao", "age": 61, "affected_side": "left", "condition": "Ischemic stroke", "therapist": "Dr Mehta", "notes": "Morning sessions"},
        scan={"uploaded_at": "2026-10-01T09:00:00", "classification": {"prediction": "Ischemic", "confidence": 0.86}, "brain_region": {"region": "parietal"}},
        summaries=[session(0), session(1, avg_match=0.7), session(2, avg_match=0.9)],
        last_plan={"plan_label": "Sensory / parietal emphasis", "next_difficulty": "medium", "logged_at": "2026-10-26T10:00:00"},
    )
    assert pdf.startswith(b"%PDF")
    t = text_of(pdf)
    for needle in ("Rehabilitation progress report", "Asha Rao", "Dr Mehta", "Ischemic", "86%", "parietal", "Sensory / parietal emphasis",
                   "3 completed sessions", "Not a diagnosis", "2026-11-02 09:00 UTC", "Patient ID: p1", "Morning sessions"):
        assert needle in t, needle


def test_the_disclaimer_is_always_present():
    assert "not a diagnosis" in text_of(build()).lower()


def test_empty_data_still_produces_a_readable_report():
    t = text_of(build())
    for needle in ("No scan uploaded yet", "No plan has been recorded yet", "No completed sessions yet"):
        assert needle in t


def test_one_session_has_no_chart_but_says_why():
    t = text_of(build(summaries=[session(0)]))
    assert "1 completed session." in t and "needs at least two sessions" in t


def test_the_few_sessions_caveat_only_appears_when_sessions_are_few():
    few = text_of(build(summaries=[session(i) for i in range(3)]))
    many = text_of(build(summaries=[session(i) for i in range(12)]))
    assert "indication, not a trend" in few and "indication" not in many


def test_low_confidence_and_rejected_scans_are_flagged():
    low = text_of(build(scan={"classification": {"prediction": "Normal", "confidence": 0.55}}))
    assert "Low confidence" in low
    rejected = text_of(build(scan={"classification": {"prediction": "Rejected", "confidence": 0.0, "rejected": True}, "warning": "Not analysed: colour photo"}))
    assert "not analysed" in rejected.lower()


# ---- hostile and awkward input --------------------------------------------------------------------
@pytest.mark.parametrize("name", [
    "<b>Rao</b> & Co", "</para>", "<para", "&amp; &lt;", '<img src="x">', "a\x00b\x07c", "x" * 5000, "अशा ☃ \U0001F600",
    "'; DROP TABLE patients; --", "{{7*7}} ${x}", "%s %d",
])
def test_hostile_text_never_breaks_the_pdf(name):
    pdf = build(profile={"name": name, "notes": name, "condition": name, "therapist": name})
    assert pdf.startswith(b"%PDF") and pages_of(pdf) >= 1


def test_markup_is_shown_literally_not_interpreted():
    t = text_of(build(profile={"name": "<b>Rao</b> & Co"}))
    assert "<b>Rao</b> & Co" in t


def test_text_the_fonts_cannot_draw_degrades_to_question_marks():
    t = text_of(build(profile={"name": "अशा Rao"}))
    assert "??? Rao" in t       # readable placeholder
    assert "■" not in t    # not the black boxes the PDF font would otherwise print


def test_very_long_notes_wrap_across_pages_without_error():
    assert pages_of(build(profile={"notes": ("word " * 1500)[:5000]})) >= 1


@pytest.mark.parametrize("bad", [None, "x", float("nan"), float("inf"), -5, 7])
def test_bad_numbers_in_summaries_are_clamped(bad):
    t = text_of(build(summaries=[session(0, avg_match=bad, avg_frustration=bad, score=bad, exercises_completed=bad)] * 2))
    assert "nan" not in t.lower() and "inf" not in t.lower()


def test_non_dict_summary_entries_are_ignored():
    assert build(summaries=[None, "x", 3, session(0)]).startswith(b"%PDF")


def test_many_sessions_are_truncated_and_paginated_quickly():
    start = time.time()
    pdf = build(summaries=[session(i, avg_match=(i % 10) / 10) for i in range(500)])
    t = text_of(pdf)
    assert "500 completed sessions" in t and "latest 40 of 500" in t
    assert pages_of(pdf) >= 2 and time.time() - start < 15


# ---- scan image -----------------------------------------------------------------------------------
@pytest.mark.parametrize("mode", ["L", "RGB", "RGBA", "P", "I;16", "1"])
def test_scan_images_of_any_mode_are_embedded_safely(tmp_path, mode):
    path = tmp_path / f"{mode.replace(';', '_')}.png"
    Image.new(mode, (80, 60)).save(path)
    pdf = build(scan={"classification": {"prediction": "Normal", "confidence": 0.9}}, scan_image=path)
    reader = pypdf.PdfReader(io.BytesIO(pdf))
    assert len(reader.pages[0].images) == 1


def test_missing_or_corrupt_images_are_skipped_not_fatal(tmp_path):
    corrupt = tmp_path / "bad.png"
    corrupt.write_bytes(b"not an image")
    for img in (tmp_path / "missing.png", corrupt, tmp_path, None):
        pdf = build(scan={"classification": {"prediction": "Normal", "confidence": 0.9}}, scan_image=img)
        assert pdf.startswith(b"%PDF") and len(pypdf.PdfReader(io.BytesIO(pdf)).pages[0].images) == 0


# ---- HTTP endpoint --------------------------------------------------------------------------------
pytest.importorskip("httpx")
from fastapi.testclient import TestClient

import server
import storage

A = {"X-Patient-Id": "alice"}
B = {"X-Patient-Id": "bob"}


@pytest.fixture()
def api(tmp_path, monkeypatch):
    monkeypatch.setattr(server, "store", storage.JsonStore(tmp_path / "data"))
    monkeypatch.setattr(server, "SCANS_DIR", tmp_path / "images")
    monkeypatch.setattr(server, "BASE_DIR", tmp_path)
    (tmp_path / "images").mkdir()
    return TestClient(server.app)


def test_endpoint_returns_a_downloadable_pdf(api):
    r = api.get("/api/report/pdf", headers=A)
    assert r.status_code == 200 and r.headers["content-type"] == "application/pdf" and r.content.startswith(b"%PDF")
    assert 'filename="rehab-report-alice-' in r.headers["content-disposition"] and r.headers["content-disposition"].endswith('.pdf"')
    assert r.headers["cache-control"] == "no-store"


def test_endpoint_reports_only_the_requesting_patients_data(api):
    api.post("/api/patient", json={"name": "Zed Zebra", "age": 50}, headers=A)
    api.post("/api/patient", json={"name": "Bea Bee"}, headers=B)
    sid = api.post("/api/session/start", json={"exercises": ["fist"], "difficulty": "easy"}, headers=A).json()["session_id"]
    for m in (0.4, 0.8):
        api.post(f"/api/session/{sid}/update", json={"match_pct": m}, headers=A)
    api.post(f"/api/session/{sid}/end", headers=A)
    alice = text_of(api.get("/api/report/pdf", headers=A).content)
    bob = text_of(api.get("/api/report/pdf", headers=B).content)
    assert "Zed Zebra" in alice and "1 completed session." in alice
    assert "Zed Zebra" not in bob and "Bea Bee" in bob and "No completed sessions yet" in bob


def test_endpoint_uses_the_latest_plan_that_names_one(api):
    api.post("/api/rehab/log", json={"plan_id": "region_parietal_sensory", "next_difficulty": "medium"}, headers=A)
    api.post("/api/rehab/log", json={"plan_id": "", "next_difficulty": "hard"}, headers=A)  # names no plan, so it is skipped
    t = text_of(api.get("/api/report/pdf", headers=A).content)
    assert "Sensory / parietal emphasis" in t and "medium" in t


def test_endpoint_rejects_invalid_patient_ids_and_survives_an_outage(api, tmp_path, monkeypatch):
    assert api.get("/api/report/pdf", headers={"X-Patient-Id": "../x"}).status_code == 400

    class Down(storage.JsonStore):
        def latest_scan(self, pid):
            raise storage.StoreUnavailable("down")

    monkeypatch.setattr(server, "store", Down(tmp_path / "down"))
    r = api.get("/api/report/pdf", headers=A)
    assert r.status_code == 503 and r.headers["content-type"].startswith("application/json")


def test_scan_image_lookup_stays_inside_the_scans_folder(api, tmp_path):
    inside = tmp_path / "images" / "a.png"
    Image.new("L", (10, 10)).save(inside)
    outside = tmp_path / "secret.png"
    Image.new("L", (10, 10)).save(outside)
    assert server._scan_image_path({"path": "images/a.png"}) == inside.resolve()
    for evil in ("secret.png", "../secret.png", "images/../secret.png", str(outside), "", None, 5):
        assert server._scan_image_path({"path": evil}) is None
    assert server._scan_image_path(None) is None and server._scan_image_path({}) is None


@pytest.mark.skipif(not MANIFEST.exists(), reason="stroke CT dataset not prepared")
def test_report_with_a_real_ct_slice_embeds_the_image(api, tmp_path):
    src = ROOT / pd.read_csv(MANIFEST).query("split == 'test'").iloc[0]["path"]
    copy = tmp_path / "images" / "real.png"
    copy.write_bytes(src.read_bytes())
    pdf = build(scan={"classification": {"prediction": "Normal", "confidence": 0.9}}, scan_image=copy)
    assert len(pypdf.PdfReader(io.BytesIO(pdf)).pages[0].images) == 1
