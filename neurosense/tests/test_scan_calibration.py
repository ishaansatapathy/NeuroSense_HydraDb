"""Scan calibration and the screening decision rule (plan tasks 8 and 12)."""
from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
import pytest

from ml import scan_calibration as sc
from ml.scan_calibration import Calibration, calibrate_probs, decide, decide_batch, fit_temperature, softmax

NAMES = ["Hemorrhagic Stroke", "Ischemic Stroke", "Normal"]
ROOT = Path(__file__).resolve().parents[1]
CAL = Calibration(temperature=0.7, normal_threshold=0.88, review_below=0.8)


def test_temperature_is_recovered_from_data_generated_with_it():
    rng = np.random.default_rng(0)
    logits = rng.normal(0, 2.5, size=(20000, 3))
    for t_true in (0.6, 1.0, 2.0):
        p = softmax(logits, t_true)
        y = np.array([rng.choice(3, p=row) for row in p])
        assert fit_temperature(logits, y) == pytest.approx(t_true, rel=0.08)


def test_fit_temperature_rejects_bad_input():
    with pytest.raises(ValueError):
        fit_temperature(np.zeros((0, 3)), np.zeros(0, dtype=int))
    with pytest.raises(ValueError):
        fit_temperature(np.zeros((3, 3)), np.zeros(2, dtype=int))


def test_calibrating_probabilities_equals_scaling_logits():
    logits = np.array([2.0, -1.0, 0.5])
    p = softmax(logits)
    assert np.allclose(calibrate_probs(p, 0.7), softmax(logits, 0.7))
    assert np.allclose(calibrate_probs(p, 1.0), p)
    out = calibrate_probs([1.0, 0.0, 0.0], 0.5)  # a zero never becomes NaN
    assert np.isfinite(out).all() and out.sum() == pytest.approx(1.0)


def raw_for(calibrated: list[float], t: float = CAL.temperature) -> list[float]:
    """Raw probabilities that calibrate to the given ones (inverse of p ** (1/T))."""
    r = np.asarray(calibrated) ** t
    return list(r / r.sum())


def test_confident_normal_is_called_normal():
    d = decide(raw_for([0.03, 0.02, 0.95]), NAMES, CAL)
    assert d["label"] == "Normal" and not d["needs_review"] and not d["screened_in"]
    assert d["p_label"] == pytest.approx(0.95) and d["p_stroke"] == pytest.approx(0.05)


def test_a_not_quite_sure_normal_is_screened_in_as_a_stroke():
    d = decide(raw_for([0.05, 0.15, 0.80]), NAMES, CAL)
    assert d["label"] == "Ischemic Stroke" and d["screened_in"] is True
    assert d["needs_review"] is True  # 0.15 for the stroke call: well below 0.8


def test_a_clear_stroke_is_not_flagged():
    d = decide(raw_for([0.90, 0.05, 0.05]), NAMES, CAL)
    assert d["label"] == "Hemorrhagic Stroke" and not d["needs_review"] and not d["screened_in"]


def test_threshold_is_inclusive():
    assert decide(raw_for([0.06, 0.06, 0.88]), NAMES, CAL)["label"] == "Normal"


def test_decide_needs_a_normal_class_and_matching_lengths():
    with pytest.raises(ValueError):
        decide([0.5, 0.5], ["A", "B"], CAL)
    with pytest.raises(ValueError):
        decide([0.2, 0.3, 0.5], NAMES[:2], CAL)


def test_batch_and_single_decisions_agree():
    rng = np.random.default_rng(1)
    logits = rng.normal(0, 3, size=(500, 3))
    pred, p_call, review = decide_batch(logits, NAMES, CAL)
    for i in range(0, 500, 7):
        d = decide(softmax(logits[i]), NAMES, CAL)
        assert NAMES[pred[i]] == d["label"] and p_call[i] == pytest.approx(d["p_label"]) and review[i] == d["needs_review"]


@pytest.mark.parametrize("block", [
    None, "x", {}, {"temperature": 0.7}, {"temperature": "a", "normal_threshold": 0.9, "review_below": 0.8},
    {"temperature": math.nan, "normal_threshold": 0.9, "review_below": 0.8},
    {"temperature": 0.0, "normal_threshold": 0.9, "review_below": 0.8},
    {"temperature": 0.7, "normal_threshold": 1.0, "review_below": 0.8},
    {"temperature": 0.7, "normal_threshold": 0.9, "review_below": 1.5},
])
def test_invalid_calibration_falls_back_to_none(block):
    assert Calibration.from_meta({"calibration": block}) is None


def test_ece_is_zero_for_perfect_calibration_and_large_when_overconfident():
    y = np.array([0, 1, 2, 0])
    assert sc.expected_calibration_error(np.eye(3)[y], y) == pytest.approx(0.0)
    wrong = np.eye(3)[(y + 1) % 3]
    assert sc.expected_calibration_error(wrong, y) == pytest.approx(1.0)


# ---- the fitting script ---------------------------------------------------------------------------
def _script():
    import importlib.util

    spec = importlib.util.spec_from_file_location("calibrate_scan", ROOT / "scripts" / "calibrate_scan.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_threshold_choice_respects_the_specificity_floor():
    mod = _script()
    rng = np.random.default_rng(2)
    y = np.array([2] * 600 + [0] * 150 + [1] * 150)
    logits = rng.normal(0, 1, size=(900, 3))
    logits[np.arange(900), y] += 4.0
    for floor in (0.9, 0.95, 0.98):
        t = mod.choose_threshold(logits, y, NAMES, 1.0, floor)
        p_n = softmax(logits)[:, 2]
        assert (p_n[y == 2] >= t).mean() >= floor
        looser = round(t + 0.01, 2)  # one step stricter for "Normal" must break the floor (or not raise sensitivity)
        if looser < 1:
            spec = (p_n[y == 2] >= looser).mean()
            sens_t, sens_l = (p_n[y != 2] < t).mean(), (p_n[y != 2] < looser).mean()
            assert spec < floor or sens_l <= sens_t


def test_an_impossible_floor_is_refused():
    with pytest.raises(SystemExit):
        _script().choose_threshold(np.zeros((10, 3)), np.array([2] * 5 + [0] * 5), NAMES, 1.0, 1.01)


def test_the_live_model_ships_a_validation_fitted_calibration():
    meta = json.loads((ROOT / "models" / "brain_scan_classifier_meta.json").read_text(encoding="utf-8"))
    cal = Calibration.from_meta(meta)
    assert cal is not None
    block = meta["calibration"]
    assert block["fitted_on"] == "validation"
    val = block["validation"]
    assert val["after"]["missed_strokes"] < val["before"]["missed_strokes"]
    assert val["after"]["specificity"] >= 0.95 and val["after"]["ece"] < val["before"]["ece"]


# ---- inference wiring ------------------------------------------------------------------------------
class FixedModel:
    """Stands in for the network: always returns the same logits."""

    def __init__(self, logits):
        import torch

        self.logits = torch.tensor([logits], dtype=torch.float32)
        self._p = torch.nn.Parameter(torch.zeros(1))

    def parameters(self):
        yield self._p

    def __call__(self, x):
        return self.logits


@pytest.fixture()
def ct_png(tmp_path):
    from PIL import Image

    path = tmp_path / "ct.png"
    Image.new("L", (300, 300), 40).save(path)
    return str(path)


def meta(calibration=None):
    m = {"idx_to_class": {str(i): n for i, n in enumerate(NAMES)}, "img_size": 64}
    if calibration:
        m["calibration"] = calibration
    return m


def test_pipeline_applies_calibration_from_the_meta(ct_png):
    pytest.importorskip("torch")
    from ml.brain_scan_pipeline import run_classification

    logits = list(np.log(raw_for([0.05, 0.15, 0.80])))
    plain = run_classification(ct_png, FixedModel(logits), meta())
    assert plain["prediction"] == "Normal" and "calibrated" not in plain
    cal = run_classification(ct_png, FixedModel(logits), meta({"temperature": 0.7, "normal_threshold": 0.88, "review_below": 0.8}))
    assert cal["prediction"] == "Ischemic" and cal["screened_in"] and cal["uncertain"] and cal["calibrated"]
    assert sum(t["probability"] for t in cal["top_predictions"]) == pytest.approx(1.0)
    assert cal["confidence"] == pytest.approx(0.15, abs=1e-4)


def _classify_with(monkeypatch, part):
    import ml.brain_scan_pipeline as pipe
    import server

    monkeypatch.setattr(pipe, "is_likely_medical_image", lambda _p: (True, ""))
    monkeypatch.setattr(pipe, "run_classification", lambda *_a: part)
    monkeypatch.setattr(server, "_load_scan_model", lambda: None)
    monkeypatch.setattr(server, "_scan_model", object())
    return server._classify_scan(str(ROOT / "website" / "public" / "rehab-twin-logo.png"))


def test_server_always_warns_that_normal_does_not_rule_out_stroke(monkeypatch):
    part = {"prediction": "Normal", "confidence": 0.97, "raw_prediction": "Normal", "calibrated": True, "p_stroke": 0.03,
            "top_predictions": [{"label": "Normal", "probability": 0.97}, {"label": "Ischemic Stroke", "probability": 0.03}],
            "uncertain": False, "screened_in": False, "review_below": 0.8}
    r = _classify_with(monkeypatch, part)
    assert "does not rule out a stroke" in r["warning"] and not r.get("is_low_confidence")
    assert r["classification"]["calibrated"] is True and r["classification"]["p_stroke"] == 0.03


def test_server_explains_screened_in_and_review(monkeypatch):
    part = {"prediction": "Ischemic", "confidence": 0.15, "raw_prediction": "Ischemic Stroke", "calibrated": True,
            "p_stroke": 0.2, "top_predictions": [{"label": "Normal", "probability": 0.8}], "uncertain": True,
            "screened_in": True, "review_below": 0.8}
    r = _classify_with(monkeypatch, part)
    assert "possible stroke to be safe" in r["warning"] and "less than 80% sure" in r["warning"]
    assert r["is_low_confidence"] is True and "does not rule out" not in r["warning"]
