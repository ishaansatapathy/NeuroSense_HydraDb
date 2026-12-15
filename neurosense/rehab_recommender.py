"""
Rehab Recommender — loads the trained plan/difficulty models and turns a
patient's brain-scan signals + session history into a concrete exercise
prescription (which gestures, what difficulty, why).

Falls back to the rule-based `scanExercisePlan` logic (mirrored here) if the
trained models aren't available yet, so the API never hard-fails.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import joblib
import numpy as np

BASE_DIR = Path(__file__).resolve().parent
MODELS_DIR = BASE_DIR / "models"

PLAN_MODEL_PATH = MODELS_DIR / "rehab_plan_classifier.joblib"
DIFF_MODEL_PATH = MODELS_DIR / "rehab_difficulty_classifier.joblib"
META_PATH = MODELS_DIR / "rehab_model_meta.json"

# Mirrors website/src/lib/scanExercisePlan.ts pools so the API and UI agree.
PLAN_POOLS: dict[str, dict[str, Any]] = {
    "hemorrhagic_grasp": {
        "label": "Hemorrhagic stroke — control & grasp",
        "description": "Low-load grasps, stability, shoulder control (avoid wide extension early).",
        "pool": ["fist", "half_fist", "tripod_grasp", "lateral_pinch", "claw",
                 "relaxed_spread", "flat_hand", "ok_sign", "arm_raise", "shoulder_abduct", "elbow_flex"],
        "anchors": ["fist", "half_fist"],
        "target": 6,
    },
    "ischemic_motor": {
        "label": "Ischemic stroke — fine motor & extension",
        "description": "Fine pinch, pointing, wrist — typical MCA territory rehab emphasis.",
        "pool": ["point", "pinch", "pinch_wide", "thumb_out", "open_hand",
                 "number_three", "number_two", "index_only", "peace_sign", "ok_sign", "elbow_flex", "wrist_circle"],
        "anchors": ["pinch", "point"],
        "target": 6,
    },
    "region_motor_frontal": {
        "label": "Motor region emphasis — reach & pinch",
        "description": "Frontal / motor cortical involvement — combine reach with fine motor.",
        "pool": ["open_hand", "fist", "point", "pinch", "tripod_grasp",
                 "arm_raise", "elbow_flex", "shoulder_abduct", "number_three"],
        "anchors": ["arm_raise"],
        "target": 6,
    },
    "region_parietal_sensory": {
        "label": "Sensory / parietal emphasis — tactile grasps",
        "description": "Pinch variants and tactile discrimination style tasks.",
        "pool": ["thumb_out", "pinch", "tripod_grasp", "lateral_pinch", "pinch_wide", "ok_sign", "point", "index_only"],
        "anchors": ["lateral_pinch"],
        "target": 6,
    },
    "region_deep": {
        "label": "Deep territory — compact control",
        "description": "Smaller amplitude hand movements; proximal shoulder control.",
        "pool": ["fist", "half_fist", "tripod_grasp", "claw", "relaxed_spread",
                 "arm_raise", "shoulder_abduct", "wrist_circle"],
        "anchors": ["half_fist"],
        "target": 6,
    },
    "region_occipital": {
        "label": "Visual / occipital guidance — pointing & fixation",
        "description": "Visually guided finger targets (no heavy load).",
        "pool": ["point", "thumb_out", "peace_sign", "ok_sign", "number_one", "number_two", "number_three", "index_only"],
        "anchors": ["point"],
        "target": 5,
    },
    "normal_mobility": {
        "label": "No acute stroke pattern — maintenance",
        "description": "Light mobility & dexterity; no stroke-specific loading.",
        "pool": ["peace_sign", "thumbs_up", "shaka", "rock_on", "spread_wide", "open_hand", "number_five", "stop_hand"],
        "anchors": [],
        "target": 5,
    },
    "uncertain_gentle": {
        "label": "Uncertain scan — gentle range",
        "description": "Safe, low-complexity poses until imaging is clearer.",
        "pool": ["open_hand", "relaxed_spread", "fist", "point", "flat_hand", "thumb_out", "half_fist"],
        "anchors": [],
        "target": 5,
    },
}

CATEGORICAL_COLS = ["stroke_type", "brain_region", "affected_side", "current_difficulty"]

DIFFICULTY_ORDER = ["easy", "medium", "hard"]
# Same cut-offs as moodFromScore() in website/src/hooks/useFrustrationDetection.ts
STRAINED_AT = 0.30
FRUSTRATED_AT = 0.55


def _as_ratio(value: Any) -> float:
    """Frustration as a 0-1 float; anything missing, non-numeric or NaN counts as 'not strained'."""
    try:
        v = float(value)
    except (TypeError, ValueError):
        return 0.0
    return min(max(v, 0.0), 1.0) if v == v else 0.0


def apply_frustration(difficulty: str, current: str, frustration: float) -> tuple[str, str | None]:
    """
    Safety rule applied AFTER the model. Stress impairs motor learning, so a strained patient is not pushed up
    and a frustrated one is eased down. It is an explicit rule, not learned: the synthetic training data has no
    real frustration signal, so a model "learning" it would only be echoing a rule we wrote ourselves.
    """
    if difficulty not in DIFFICULTY_ORDER:
        return difficulty, None
    target = DIFFICULTY_ORDER.index(difficulty)
    base = DIFFICULTY_ORDER.index(current) if current in DIFFICULTY_ORDER else target
    f = _as_ratio(frustration)
    if f >= FRUSTRATED_AT:
        new = max(min(target, base) - 1, 0)
        verb = "easing difficulty" if new < base else "staying at the easiest level"
        return DIFFICULTY_ORDER[new], f"Last session showed high strain ({f * 100:.0f}%), so {verb} to protect motor learning."
    if f >= STRAINED_AT and target > base:
        return DIFFICULTY_ORDER[base], f"Last session showed moderate strain ({f * 100:.0f}%), so difficulty is held instead of increased."
    return difficulty, None


# Trend over the last few sessions (match 0-1, oldest first, the session just finished last)
TREND_WINDOW = 3
STEADY_HIGH = 0.70   # every session in the window at or above this: ready for the next level
DECLINE_DROP = 0.10  # falling every session and this much lower overall: not the moment to push


def apply_trend(difficulty: str, current: str, recent_match: list[float] | None) -> tuple[str, str | None]:
    """
    Rule applied AFTER the model and BEFORE the strain rule. The model only sees the last session; this looks at the
    last three, so one lucky or bad day does not move the level. Steady high match while the model holds → one step
    up; match falling session after session while the model wants to raise → hold. Fewer than three sessions: no
    change. Like the strain rule it is explicit, not learned.
    """
    if difficulty not in DIFFICULTY_ORDER or current not in DIFFICULTY_ORDER:
        return difficulty, None
    window = [_as_ratio(v) for v in (recent_match or [])][-TREND_WINDOW:]
    if len(window) < TREND_WINDOW:
        return difficulty, None
    target, base = DIFFICULTY_ORDER.index(difficulty), DIFFICULTY_ORDER.index(current)
    shown = " → ".join(f"{v * 100:.0f}%" for v in window)
    falling = all(b < a for a, b in zip(window, window[1:])) and window[0] - window[-1] >= DECLINE_DROP
    if falling and target > base:
        return current, f"Match has fallen {len(window)} sessions in a row ({shown}), so difficulty is held until it recovers."
    if min(window) >= STEADY_HIGH and target == base and base < len(DIFFICULTY_ORDER) - 1:
        return (
            DIFFICULTY_ORDER[base + 1],
            f"Match stayed at {STEADY_HIGH * 100:.0f}% or more for {len(window)} sessions ({shown}), so difficulty steps up one level.",
        )
    return difficulty, None


def adjust_difficulty(difficulty: str, raw: dict[str, Any]) -> tuple[str, str | None]:
    """The model's difficulty through both rules: trend first, then strain, so safety always has the last word."""
    current = str(raw.get("current_difficulty", "easy"))
    difficulty, trend_note = apply_trend(difficulty, current, raw.get("recent_match_pcts"))
    difficulty, strain_note = apply_frustration(difficulty, current, raw.get("avg_frustration", 0.0))
    return difficulty, strain_note or trend_note


class RehabRecommender:
    def __init__(self) -> None:
        self.plan_bundle: dict[str, Any] | None = None
        self.diff_bundle: dict[str, Any] | None = None
        self.meta: dict[str, Any] = {}
        self._load()

    def _load(self) -> None:
        if PLAN_MODEL_PATH.exists():
            self.plan_bundle = joblib.load(PLAN_MODEL_PATH)
        if DIFF_MODEL_PATH.exists():
            self.diff_bundle = joblib.load(DIFF_MODEL_PATH)
        if META_PATH.exists():
            self.meta = json.loads(META_PATH.read_text())

    @property
    def is_trained(self) -> bool:
        return self.plan_bundle is not None and self.diff_bundle is not None

    def _safe_cat_encode(self, bundle: dict[str, Any], col: str, value: str) -> int:
        le = bundle["cat_encoders"][col]
        value = str(value)
        if value in le.classes_:
            return int(le.transform([value])[0])
        # Unseen category → fall back to most frequent-looking class (index 0)
        return 0

    def _build_feature_row(self, bundle: dict[str, Any], features: dict[str, Any]) -> np.ndarray:
        row: list[float] = []
        for col in bundle["feature_cols"]:
            if col in CATEGORICAL_COLS:
                row.append(self._safe_cat_encode(bundle, col, features.get(col, "")))
            else:
                row.append(float(features.get(col, 0.0)))
        return np.array([row], dtype=float)

    def _engineer(self, raw: dict[str, Any]) -> dict[str, Any]:
        session_num = int(raw.get("session_num", 1))
        avg_severity = float(raw.get("avg_severity", 0.3))
        lesion_coverage_pct = float(raw.get("lesion_coverage_pct", 5.0))
        zones_affected = int(raw.get("zones_affected", 1))
        avg_match_pct = float(raw.get("avg_match_pct", 0.3))

        out = dict(raw)
        out["session_progress"] = min(max(session_num / 25.0, 0.0), 1.0)
        out["damage_index"] = (
            avg_severity * 0.5
            + min(lesion_coverage_pct / 35.0, 1.0) * 0.3
            + min(zones_affected / 4.0, 1.0) * 0.2
        )
        out["recovering"] = 1 if avg_match_pct > 0.55 else 0
        return out

    def recommend(self, raw_features: dict[str, Any]) -> dict[str, Any]:
        """
        raw_features expected keys:
          stroke_type, brain_region, affected_side, current_difficulty,
          session_num, scan_confidence, lesion_coverage_pct, zones_affected,
          avg_severity, avg_match_pct, session_score
        """
        features = self._engineer(raw_features)

        if not self.is_trained:
            return self._rule_based_fallback(raw_features)

        plan_bundle = self.plan_bundle
        diff_bundle = self.diff_bundle
        assert plan_bundle is not None and diff_bundle is not None

        X_plan = self._build_feature_row(plan_bundle, features)
        X_plan_scaled = plan_bundle["scaler"].transform(X_plan)
        plan_pred_idx = plan_bundle["model"].predict(X_plan_scaled)[0]
        plan_id = str(plan_bundle["label_encoder"].inverse_transform([plan_pred_idx])[0])
        plan_proba = plan_bundle["model"].predict_proba(X_plan_scaled)[0]
        plan_confidence = float(np.max(plan_proba))

        X_diff = self._build_feature_row(diff_bundle, features)
        X_diff_scaled = diff_bundle["scaler"].transform(X_diff)
        diff_pred_idx = diff_bundle["model"].predict(X_diff_scaled)[0]
        difficulty = str(diff_bundle["label_encoder"].inverse_transform([diff_pred_idx])[0])
        difficulty, rule_note = adjust_difficulty(difficulty, raw_features)

        pool_def = PLAN_POOLS.get(plan_id, PLAN_POOLS["uncertain_gentle"])
        exercises = self._pick_exercises(pool_def, raw_features)

        return {
            "source": "ml_model",
            "plan_id": plan_id,
            "plan_label": pool_def["label"],
            "plan_description": pool_def["description"],
            "plan_confidence": round(plan_confidence, 4),
            "recommended_difficulty": difficulty,
            "exercises": exercises,
            "reasoning": (reasons := self._explain(raw_features, plan_id, difficulty, rule_note)),
            "difficulty_reason": reasons[1],
            "model_accuracy": {
                "plan": self.meta.get("plan_accuracy"),
                "difficulty": self.meta.get("difficulty_accuracy"),
            },
        }

    def _pick_exercises(self, pool_def: dict[str, Any], raw: dict[str, Any]) -> list[str]:
        anchors = list(pool_def.get("anchors", []))
        pool = [g for g in pool_def["pool"] if g not in anchors]
        target = int(pool_def.get("target", 5))

        avg_severity = float(raw.get("avg_severity", 0.3))
        lesion_coverage_pct = float(raw.get("lesion_coverage_pct", 5.0))
        zones_affected = int(raw.get("zones_affected", 1))
        if avg_severity >= 0.7:
            target += 1
        if lesion_coverage_pct >= 15:
            target += 1
        if zones_affected >= 4:
            target += 1
        target = min(max(target, 3), len(pool_def["pool"]))

        # hashlib, not hash(): str hashes are randomised per process, which changed the picks after every restart
        seed_key = f"{raw.get('scan_id','')}-{raw.get('stroke_type','')}-{raw.get('brain_region','')}"
        rng = np.random.default_rng(int(hashlib.sha1(seed_key.encode("utf-8")).hexdigest()[:8], 16))
        rest = pool.copy()
        rng.shuffle(rest)

        picked: list[str] = []
        for g in anchors + rest:
            if g not in picked:
                picked.append(g)
            if len(picked) >= target:
                break
        return picked

    def _explain(self, raw: dict[str, Any], plan_id: str, difficulty: str, rule_note: str | None = None) -> list[str]:
        """Three lines: the plan, then the difficulty (index 1, also sent alone as difficulty_reason), then why it helps."""
        reasons = []
        stroke = raw.get("stroke_type", "Unknown")
        region = raw.get("brain_region", "unknown")
        session_num = int(raw.get("session_num", 1))
        avg_match = float(raw.get("avg_match_pct", 0.0))
        current = str(raw.get("current_difficulty", "easy"))

        reasons.append(f"Scan indicates {stroke} with {region} involvement → prescribed '{plan_id}' exercise family.")
        # Describe the difficulty change that actually happens, not the one the match score alone would suggest.
        if rule_note:  # the strain or trend rule changed the model's difficulty: say why
            reasons.append(rule_note)
        elif session_num <= 2:
            reasons.append(f"Early session — {difficulty} difficulty while a safe movement baseline is built.")
        else:
            order = DIFFICULTY_ORDER
            if difficulty in order and current in order and order.index(difficulty) > order.index(current):
                reasons.append(f"Last session match was {avg_match*100:.0f}% — increasing difficulty to keep driving neuroplastic adaptation.")
            elif difficulty in order and current in order and order.index(difficulty) < order.index(current):
                reasons.append(f"Last session match was {avg_match*100:.0f}% — easing difficulty to avoid frustration/compensatory movement.")
            else:
                reasons.append(f"Last session match was {avg_match*100:.0f}% — holding difficulty steady for consistent repetition.")
        reasons.append("Repeating this plan regularly reinforces the surviving neural pathways tied to the affected region (neuroplasticity).")
        return reasons

    def _rule_based_fallback(self, raw: dict[str, Any]) -> dict[str, Any]:
        stroke = str(raw.get("stroke_type", "")).lower()
        region = str(raw.get("brain_region", "")).lower()
        if "hemorrhagic" in stroke:
            plan_id = "hemorrhagic_grasp"
        elif "ischemic" in stroke:
            plan_id = "ischemic_motor"
        elif "normal" in stroke:
            plan_id = "normal_mobility"
        else:
            plan_id = "uncertain_gentle"
        if "parietal" in region:
            plan_id = "region_parietal_sensory"
        elif "frontal" in region:
            plan_id = "region_motor_frontal"
        elif "deep" in region or "basal" in region:
            plan_id = "region_deep"
        elif "occipital" in region:
            plan_id = "region_occipital"

        pool_def = PLAN_POOLS.get(plan_id, PLAN_POOLS["uncertain_gentle"])
        exercises = self._pick_exercises(pool_def, raw)
        current = str(raw.get("current_difficulty", "easy"))
        difficulty, rule_note = adjust_difficulty(current, raw)
        return {
            "source": "rule_based_fallback",
            "plan_id": plan_id,
            "plan_label": pool_def["label"],
            "plan_description": pool_def["description"],
            "plan_confidence": None,
            "recommended_difficulty": difficulty,
            "exercises": exercises,
            "reasoning": (reasons := self._explain(raw, plan_id, difficulty, rule_note)),
            "difficulty_reason": reasons[1],
            "model_accuracy": None,
        }


_recommender: RehabRecommender | None = None


def get_recommender() -> RehabRecommender:
    global _recommender
    if _recommender is None:
        _recommender = RehabRecommender()
    return _recommender
