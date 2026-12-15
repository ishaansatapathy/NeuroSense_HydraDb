"""Frustration-aware difficulty, stable exercise picks, and the progress/recommend API contract."""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

import rehab_recommender as rr
from rehab_recommender import RehabRecommender, apply_frustration

ROOT = Path(__file__).resolve().parents[1]
needs_models = pytest.mark.skipif(
    not (rr.PLAN_MODEL_PATH.exists() and rr.DIFF_MODEL_PATH.exists()), reason="rehab models not trained"
)

BASE = {
    "stroke_type": "Ischemic Stroke", "brain_region": "parietal", "affected_side": "left",
    "current_difficulty": "medium", "session_num": 6, "scan_confidence": 0.9,
    "lesion_coverage_pct": 12.0, "zones_affected": 3, "avg_severity": 0.6,
    "avg_match_pct": 0.8, "session_score": 40, "scan_id": "t1",
}


# ---- the rule itself ------------------------------------------------------------------------------
@pytest.mark.parametrize(
    "model, current, frustration, expected",
    [
        ("hard", "medium", 0.9, "easy"),     # frustrated: one step below the lower of model/current
        ("medium", "hard", 0.9, "easy"),
        ("medium", "medium", 0.6, "easy"),
        ("easy", "easy", 0.9, "easy"),       # cannot go below the easiest level
        ("hard", "medium", 0.4, "medium"),   # strained: hold, do not increase
        ("medium", "easy", 0.35, "easy"),
        ("easy", "medium", 0.4, "easy"),     # strained but model already eases: leave it
        ("medium", "medium", 0.4, "medium"),
        ("hard", "medium", 0.1, "hard"),     # calm: model decides
        ("medium", "easy", 0.0, "medium"),
    ],
)
def test_frustration_rule(model, current, frustration, expected):
    assert apply_frustration(model, current, frustration)[0] == expected


def test_note_only_when_the_rule_changes_something_or_floors():
    assert apply_frustration("hard", "medium", 0.1)[1] is None
    assert "high strain" in apply_frustration("hard", "medium", 0.9)[1]
    assert "easiest" in apply_frustration("easy", "easy", 0.9)[1]
    assert "moderate strain" in apply_frustration("hard", "medium", 0.4)[1]


@pytest.mark.parametrize("bad", [None, "abc", float("nan"), -3, [], {}])
def test_bad_frustration_values_count_as_calm(bad):
    assert apply_frustration("hard", "medium", bad) == ("hard", None)


def test_frustration_above_one_is_clamped_not_rejected():
    assert apply_frustration("hard", "medium", 7)[0] == "easy"


def test_unknown_difficulty_is_returned_untouched():
    assert apply_frustration("expert", "medium", 0.9) == ("expert", None)


# ---- recommender ----------------------------------------------------------------------------------
@needs_models
def test_model_path_eases_when_frustrated():
    rec = RehabRecommender()
    calm = rec.recommend({**BASE, "avg_frustration": 0.0})
    upset = rec.recommend({**BASE, "avg_frustration": 0.8})
    order = rr.DIFFICULTY_ORDER
    assert order.index(upset["recommended_difficulty"]) < order.index("medium")
    assert order.index(upset["recommended_difficulty"]) <= order.index(calm["recommended_difficulty"])
    assert any("strain" in line for line in upset["reasoning"])
    assert upset["plan_id"] == calm["plan_id"]  # frustration changes pace, not the plan


@needs_models
def test_reasoning_matches_the_difficulty_actually_returned():
    rec = RehabRecommender()
    out = rec.recommend({**BASE, "avg_frustration": 0.0})
    text = " ".join(out["reasoning"])
    order = rr.DIFFICULTY_ORDER
    if order.index(out["recommended_difficulty"]) > order.index("medium"):
        assert "increasing" in text
    elif order.index(out["recommended_difficulty"]) < order.index("medium"):
        assert "easing" in text
    else:
        assert "holding" in text


def test_fallback_path_applies_frustration_too():
    rec = RehabRecommender()
    rec.plan_bundle = rec.diff_bundle = None  # force the rule-based path
    calm = rec.recommend({**BASE, "avg_frustration": 0.0})
    upset = rec.recommend({**BASE, "avg_frustration": 0.8})
    assert calm["source"] == upset["source"] == "rule_based_fallback"
    assert calm["recommended_difficulty"] == "medium"
    assert upset["recommended_difficulty"] == "easy"


def test_exercise_picks_survive_a_restart():
    """hash() is randomised per process; the picks must not depend on it."""
    code = (
        "import json, rehab_recommender as r;"
        "rec = r.RehabRecommender();"
        f"print(json.dumps(rec._pick_exercises(r.PLAN_POOLS['region_parietal_sensory'], {json.dumps(BASE)})))"
    )
    outputs = set()
    for seed in ("1", "2", "3"):
        env = {**os.environ, "PYTHONHASHSEED": seed}
        outputs.add(subprocess.run([sys.executable, "-c", code], cwd=ROOT, env=env, capture_output=True, text=True, check=True).stdout.strip())
    assert len(outputs) == 1


# ---- trend over the last sessions -----------------------------------------------------------------
@pytest.mark.parametrize(
    "model, current, recent, expected",
    [
        ("medium", "medium", [0.72, 0.75, 0.80], "hard"),    # steady high while the model holds → step up
        ("easy", "easy", [0.9, 0.85, 0.71], "medium"),
        ("hard", "hard", [0.9, 0.9, 0.9], "hard"),          # already at the top
        ("medium", "medium", [0.69, 0.9, 0.9], "medium"),   # one session under 70%: not steady
        ("easy", "medium", [0.8, 0.8, 0.8], "easy"),        # the model wants easier: the trend does not argue
        ("hard", "medium", [0.8, 0.65, 0.5], "medium"),     # falling every session while the model raises → hold
        ("hard", "medium", [0.8, 0.78, 0.76], "hard"),      # falling, but by under 10 points overall
        ("hard", "medium", [0.5, 0.7, 0.6], "hard"),        # not falling every session
        ("medium", "medium", [0.8, 0.8], "medium"),         # under three sessions: no trend yet
        ("medium", "medium", [], "medium"),
        ("medium", "medium", None, "medium"),
    ],
)
def test_trend_rule(model, current, recent, expected):
    assert rr.apply_trend(model, current, recent)[0] == expected


def test_trend_uses_only_the_last_three_sessions():
    assert rr.apply_trend("medium", "medium", [0.1, 0.2, 0.8, 0.8, 0.8])[0] == "hard"


def test_trend_note_names_the_numbers():
    out, note = rr.apply_trend("medium", "medium", [0.72, 0.75, 0.80])
    assert out == "hard" and "72% → 75% → 80%" in note
    assert rr.apply_trend("medium", "medium", [0.5, 0.5, 0.5]) == ("medium", None)


def test_strain_overrides_the_trend():
    raw = {"current_difficulty": "medium", "recent_match_pcts": [0.8, 0.8, 0.8], "avg_frustration": 0.6}
    out, note = rr.adjust_difficulty("medium", raw)
    assert out == "easy" and "strain" in note


def test_fallback_path_follows_the_trend():
    rec = RehabRecommender()
    rec.plan_bundle = rec.diff_bundle = None
    out = rec.recommend({**BASE, "recent_match_pcts": [0.75, 0.8, 0.85]})
    assert out["recommended_difficulty"] == "hard"
    assert any("steps up" in line for line in out["reasoning"])


def test_difficulty_reason_is_the_difficulty_line():
    rec = RehabRecommender()
    rec.plan_bundle = rec.diff_bundle = None
    out = rec.recommend({**BASE, "avg_frustration": 0.8})
    assert out["difficulty_reason"] == out["reasoning"][1] and "strain" in out["difficulty_reason"]
