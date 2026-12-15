"""
Generate synthetic rehab training data based on neuroplasticity principles.

Each row represents one rehab session. The model learns:
  stroke profile + past performance → best exercise plan + difficulty

Run:
    py -3 generate_rehab_data.py
Output:
    data/rehab_training/rehab_sessions.csv   (raw rows)
    data/rehab_training/rehab_labels.csv     (plan labels for training)
"""
from __future__ import annotations

import random
import numpy as np
import pandas as pd
from pathlib import Path

SEED = 42
random.seed(SEED)
np.random.seed(SEED)

OUT_DIR = Path(__file__).resolve().parent / "data" / "rehab_training"
OUT_DIR.mkdir(parents=True, exist_ok=True)

# ── Stroke type → default plan ──────────────────────────────────────────────
STROKE_TYPES = ["Hemorrhagic Stroke", "Ischemic Stroke", "Normal"]
BRAIN_REGIONS = ["frontal", "parietal", "deep", "lateral", "occipital", "unknown"]
AFFECTED_SIDES = ["left", "right"]
DIFFICULTIES = ["easy", "medium", "hard"]

PLAN_IDS = [
    "hemorrhagic_grasp",
    "ischemic_motor",
    "region_motor_frontal",
    "region_parietal_sensory",
    "region_deep",
    "region_occipital",
    "normal_mobility",
    "uncertain_gentle",
]

# Stroke + region → ground-truth plan (neuroplasticity evidence-based)
def _true_plan(stroke: str, region: str, confidence: float) -> str:
    if confidence < 0.5:
        return "uncertain_gentle"
    if "Hemorrhagic" in stroke:
        if region == "deep":
            return "region_deep"
        if region == "frontal":
            return "region_motor_frontal"
        return "hemorrhagic_grasp"
    if "Ischemic" in stroke:
        if region == "parietal":
            return "region_parietal_sensory"
        if region == "frontal":
            return "region_motor_frontal"
        if region == "lateral":
            return "ischemic_motor"
        if region == "occipital":
            return "region_occipital"
        return "ischemic_motor"
    if "Normal" in stroke:
        return "normal_mobility"
    return "uncertain_gentle"


def _difficulty_next(current_diff: str, avg_match: float, session_num: int) -> str:
    """Adaptive difficulty: progress if match > 70%, regress if < 40%."""
    order = ["easy", "medium", "hard"]
    idx = order.index(current_diff)
    if avg_match > 0.70 and session_num >= 3:
        return order[min(idx + 1, 2)]
    if avg_match < 0.40:
        return order[max(idx - 1, 0)]
    return current_diff


def _learning_curve(session_num: int, base: float, plateau: float = 0.85, k: float = 0.08) -> float:
    """Sigmoid learning curve — models neuroplasticity-driven improvement."""
    return base + (plateau - base) * (1 - np.exp(-k * session_num))


def generate_patients(n_patients: int = 120, sessions_per_patient: int = 20) -> pd.DataFrame:
    rows = []

    for pid in range(n_patients):
        stroke = random.choices(STROKE_TYPES, weights=[0.35, 0.45, 0.20])[0]
        region = random.choices(BRAIN_REGIONS, weights=[0.20, 0.18, 0.22, 0.18, 0.12, 0.10])[0]
        side = random.choice(AFFECTED_SIDES)
        confidence = np.random.uniform(0.45, 0.98)
        lesion_coverage = np.random.uniform(2.0, 35.0) if "Normal" not in stroke else np.random.uniform(0.0, 5.0)
        zones_affected = np.random.randint(1, 5) if "Normal" not in stroke else 0
        avg_severity = np.random.uniform(0.3, 0.9) if "Normal" not in stroke else np.random.uniform(0.0, 0.2)

        plan_id = _true_plan(stroke, region, confidence)
        difficulty = "easy"
        base_match = np.random.uniform(0.15, 0.40)  # start low

        for sn in range(1, sessions_per_patient + 1):
            ideal_match = _learning_curve(sn, base_match)
            noise = np.random.normal(0, 0.06)
            # Harder difficulty → slightly lower match on that session
            diff_penalty = {"easy": 0.0, "medium": -0.05, "hard": -0.12}[difficulty]
            avg_match = float(np.clip(ideal_match + noise + diff_penalty, 0.05, 0.98))
            score = int(avg_match * 100 * (6 if "normal" not in plan_id else 5))
            next_diff = _difficulty_next(difficulty, avg_match, sn)

            rows.append({
                "patient_id": f"P{pid:04d}",
                "session_num": sn,
                "stroke_type": stroke,
                "brain_region": region,
                "affected_side": side,
                "scan_confidence": round(confidence, 3),
                "lesion_coverage_pct": round(lesion_coverage, 2),
                "zones_affected": zones_affected,
                "avg_severity": round(avg_severity, 3),
                "current_difficulty": difficulty,
                "avg_match_pct": round(avg_match, 3),
                "session_score": score,
                # Labels
                "recommended_plan": plan_id,
                "next_difficulty": next_diff,
                "improvement_flag": int(avg_match > 0.55 and sn > 5),
            })
            difficulty = next_diff

    return pd.DataFrame(rows)


def main():
    print("[rehab-data] Generating synthetic rehab training data...")
    df = generate_patients(n_patients=150, sessions_per_patient=25)
    print(f"[rehab-data] {len(df)} rows | {df['patient_id'].nunique()} patients | {df['recommended_plan'].nunique()} plan classes")

    sessions_path = OUT_DIR / "rehab_sessions.csv"
    df.to_csv(sessions_path, index=False)
    print(f"[rehab-data] Saved → {sessions_path}")

    # Class distribution
    print("\nPlan distribution:")
    print(df["recommended_plan"].value_counts().to_string())
    print("\nDifficulty progression:")
    print(df["next_difficulty"].value_counts().to_string())


if __name__ == "__main__":
    main()
