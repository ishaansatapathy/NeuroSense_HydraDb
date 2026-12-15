"""
Train the Rehab Recommendation Model.

Two models are trained and saved:
  1. Plan Classifier   — predicts which exercise plan to prescribe
  2. Difficulty Regressor — predicts next session difficulty (0=easy, 1=medium, 2=hard)

Run:
    py -3 generate_rehab_data.py   # first, generate data
    py -3 train_rehab_model.py
Output:
    models/rehab_plan_classifier.joblib
    models/rehab_difficulty_classifier.joblib
    models/rehab_model_meta.json
"""
from __future__ import annotations

import json
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import GradientBoostingClassifier, RandomForestClassifier
from sklearn.metrics import classification_report, accuracy_score
from sklearn.model_selection import GroupShuffleSplit, StratifiedGroupKFold, cross_val_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import LabelEncoder, StandardScaler

BASE_DIR = Path(__file__).resolve().parent
DATA_PATH = BASE_DIR / "data" / "rehab_training" / "rehab_sessions.csv"
COLLECTED_PATH = BASE_DIR / "data" / "rehab_training" / "collected_sessions.csv"
# Real sessions are rare next to the synthetic bootstrap set, so each one counts more.
REAL_ROW_REPEAT = 5
MODELS_DIR = BASE_DIR / "models"
MODELS_DIR.mkdir(parents=True, exist_ok=True)

CATEGORICAL_COLS = ["stroke_type", "brain_region", "affected_side", "current_difficulty"]
NUMERIC_COLS = [
    "session_num",
    "scan_confidence",
    "lesion_coverage_pct",
    "zones_affected",
    "avg_severity",
    "avg_match_pct",
    "session_score",
]
PLAN_TARGET = "recommended_plan"
DIFF_TARGET = "next_difficulty"


def encode_categoricals(df: pd.DataFrame) -> tuple[pd.DataFrame, dict[str, LabelEncoder]]:
    encoders: dict[str, LabelEncoder] = {}
    out = df.copy()
    for col in CATEGORICAL_COLS:
        le = LabelEncoder()
        out[col] = le.fit_transform(out[col].astype(str))
        encoders[col] = le
    return out, encoders


def build_features(df: pd.DataFrame) -> pd.DataFrame:
    """Engineer a few derived features to help the model."""
    out = df.copy()
    # Normalised session number (0-1 over 25 sessions)
    out["session_progress"] = (out["session_num"] / 25.0).clip(0, 1)
    # Combined severity signal
    out["damage_index"] = (
        out["avg_severity"] * 0.5
        + (out["lesion_coverage_pct"] / 35.0).clip(0, 1) * 0.3
        + (out["zones_affected"] / 4.0).clip(0, 1) * 0.2
    )
    # Is patient showing good recovery?
    out["recovering"] = (out["avg_match_pct"] > 0.55).astype(int)
    return out


def load_collected() -> pd.DataFrame:
    """
    Real sessions logged by /api/rehab/log, from PostgreSQL when DATABASE_URL is set and from the CSV otherwise,
    mapped onto the synthetic schema. Rows missing any model input or label are dropped, not guessed.
    """
    import storage

    store = storage.make_store()
    try:
        rows = store.export_rehab_logs()
    except storage.StoreUnavailable as e:
        raise SystemExit(f"[train] cannot read real sessions ({e}). Unset DATABASE_URL to train on the CSV only.")
    finally:
        store.close()
    if not rows:
        return pd.DataFrame()
    real = pd.DataFrame(rows)
    labels = ["plan_id", "next_difficulty"]
    for col in NUMERIC_COLS:
        real[col] = pd.to_numeric(real[col], errors="coerce")
    for col in CATEGORICAL_COLS + labels:
        real[col] = real[col].replace("", np.nan)
    real = real.dropna(subset=CATEGORICAL_COLS + NUMERIC_COLS + labels)
    if real.empty:
        return real
    real = real.rename(columns={"plan_id": "recommended_plan"})
    real["patient_id"] = "REAL_" + real["patient_id"].astype(str)
    return pd.concat([real] * REAL_ROW_REPEAT, ignore_index=True)


def patient_split(groups: np.ndarray, seed: int = 42) -> tuple[np.ndarray, np.ndarray]:
    """Hold out whole patients so no patient's sessions appear in both train and test."""
    splitter = GroupShuffleSplit(n_splits=1, test_size=0.2, random_state=seed)
    train_idx, test_idx = next(splitter.split(np.zeros(len(groups)), groups=groups))
    return train_idx, test_idx


def train_plan_classifier(X_train, y_train, X_test, y_test, label_names):
    print("\n─── Plan Classifier (RandomForest) ───")
    clf = RandomForestClassifier(
        n_estimators=300,
        max_depth=12,
        min_samples_leaf=4,
        class_weight="balanced",
        random_state=42,
        n_jobs=-1,
    )
    clf.fit(X_train, y_train)
    preds = clf.predict(X_test)
    acc = accuracy_score(y_test, preds)
    print(f"Test accuracy: {acc:.4f}")
    print(classification_report(y_test, preds, labels=range(len(label_names)), target_names=label_names, zero_division=0))
    return clf, acc


def patient_cv_accuracy(X, y, groups) -> float:
    cv = StratifiedGroupKFold(n_splits=5, shuffle=True, random_state=42)
    clf = RandomForestClassifier(n_estimators=150, max_depth=12, min_samples_leaf=4,
                                 class_weight="balanced", random_state=42, n_jobs=-1)
    scores = cross_val_score(clf, X, y, cv=cv, groups=groups, scoring="accuracy")
    print(f"5-fold patient-grouped CV: {scores.mean():.4f} ± {scores.std():.4f}")
    return float(scores.mean())


def train_difficulty_classifier(X_train, y_train, X_test, y_test, label_names):
    print("\n─── Difficulty Classifier (GradientBoosting) ───")
    clf = GradientBoostingClassifier(
        n_estimators=200,
        max_depth=5,
        learning_rate=0.08,
        random_state=42,
    )
    clf.fit(X_train, y_train)
    preds = clf.predict(X_test)
    acc = accuracy_score(y_test, preds)
    print(f"Test accuracy: {acc:.4f}")
    print(classification_report(y_test, preds, labels=range(len(label_names)), target_names=label_names, zero_division=0))
    return clf, acc


def main():
    if not DATA_PATH.exists():
        print(f"[train] Data not found at {DATA_PATH}. Run generate_rehab_data.py first.")
        return

    print(f"[train] Loading {DATA_PATH}...")
    df = pd.read_csv(DATA_PATH)
    real = load_collected()
    n_real = len(real) // REAL_ROW_REPEAT if len(real) else 0
    if n_real:
        df = pd.concat([df, real[df.columns.intersection(real.columns)]], ignore_index=True)
    print(f"[train] {len(df)} rows | {df['patient_id'].nunique()} patients | {n_real} real sessions")

    df = build_features(df)
    df_enc, cat_encoders = encode_categoricals(df)

    feature_cols = CATEGORICAL_COLS + NUMERIC_COLS + ["session_progress", "damage_index", "recovering"]
    groups = df_enc["patient_id"].astype(str).values
    train_idx, test_idx = patient_split(groups)

    # ── Plan classifier ──────────────────────────────────────────────────────
    plan_le = LabelEncoder()
    y_plan = plan_le.fit_transform(df_enc[PLAN_TARGET].astype(str))
    X = df_enc[feature_cols].values.astype(float)

    scaler = StandardScaler()
    X_tr_s = scaler.fit_transform(X[train_idx])
    X_te_s = scaler.transform(X[test_idx])
    y_tr, y_te = y_plan[train_idx], y_plan[test_idx]

    plan_clf, plan_acc = train_plan_classifier(X_tr_s, y_tr, X_te_s, y_te, plan_le.classes_)
    plan_cv = patient_cv_accuracy(scaler.transform(X), y_plan, groups)

    plan_path = MODELS_DIR / "rehab_plan_classifier.joblib"
    joblib.dump({
        "model": plan_clf,
        "scaler": scaler,
        "label_encoder": plan_le,
        "cat_encoders": cat_encoders,
        "feature_cols": feature_cols,
        "accuracy": plan_acc,
    }, plan_path)
    print(f"\n[train] Plan classifier saved → {plan_path}")

    # ── Difficulty classifier ────────────────────────────────────────────────
    diff_le = LabelEncoder()
    y_diff = diff_le.fit_transform(df_enc[DIFF_TARGET].astype(str))

    diff_clf, diff_acc = train_difficulty_classifier(
        X_tr_s, y_diff[train_idx], X_te_s, y_diff[test_idx], diff_le.classes_
    )

    diff_path = MODELS_DIR / "rehab_difficulty_classifier.joblib"
    joblib.dump({
        "model": diff_clf,
        "scaler": scaler,
        "label_encoder": diff_le,
        "cat_encoders": cat_encoders,
        "feature_cols": feature_cols,
        "accuracy": diff_acc,
    }, diff_path)
    print(f"[train] Difficulty classifier saved → {diff_path}")

    # ── Meta JSON ────────────────────────────────────────────────────────────
    meta = {
        "plan_classifier": str(plan_path.name),
        "difficulty_classifier": str(diff_path.name),
        "plan_accuracy": round(plan_acc, 4),
        "plan_cv_accuracy": round(plan_cv, 4),
        "difficulty_accuracy": round(diff_acc, 4),
        "feature_cols": feature_cols,
        "plan_classes": list(plan_le.classes_),
        "difficulty_classes": list(diff_le.classes_),
        "categorical_cols": CATEGORICAL_COLS,
        "numeric_cols": NUMERIC_COLS,
        "evaluation": "held-out patients (group split)",
        "real_sessions": n_real,
    }
    meta_path = MODELS_DIR / "rehab_model_meta.json"
    meta_path.write_text(json.dumps(meta, indent=2))
    print(f"[train] Meta saved → {meta_path}")
    print(f"\n[train] Done. Plan acc={plan_acc:.3f} | Difficulty acc={diff_acc:.3f}")


if __name__ == "__main__":
    main()
