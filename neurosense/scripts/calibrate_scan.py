"""
Fit the scan model's calibration and decision rule on VALIDATION, freeze it, then report the test split once
(plan tasks 8 and 12).

    python scripts/calibrate_scan.py --name baseline             # fit, evaluate, write into the meta JSON
    python scripts/calibrate_scan.py --name baseline --dry-run   # print only

Reads data/processed/stroke_ct/<name>_logits.npz (written by train_scan_ct.py). Writes a "calibration" block into
models/brain_scan_<name>_meta.json, and into models/brain_scan_classifier_meta.json when that run is the one the server
loads (same checkpoint hash), so the server picks it up on restart.

Choices are made on validation only:
  * temperature: minimises validation NLL;
  * normal_threshold: the highest stroke sensitivity whose specificity stays >= --min-specificity (ties: higher
    specificity), searched on a 0.01 grid so it never sits exactly on one validation sample;
  * review_below: a policy value (default 0.80), not tuned; calibrated, so "below 80% sure" means what it says.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from ml.scan_calibration import (  # noqa: E402
    NORMAL,
    Calibration,
    decide_batch,
    expected_calibration_error,
    fit_temperature,
    softmax,
)

DATA_DIR = ROOT / "data" / "processed" / "stroke_ct"
MODELS_DIR = ROOT / "models"


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def class_names(meta: dict[str, Any]) -> list[str]:
    m = meta["idx_to_class"]
    return [m[str(i)] for i in range(len(m))]


def metrics(logits: np.ndarray, y: np.ndarray, names: list[str], cal: Calibration | None) -> dict[str, Any]:
    """Everything a model card needs, for either the plain argmax rule (cal=None) or the calibrated rule."""
    n = names.index(NORMAL)
    if cal is None:
        p = softmax(logits)
        pred, p_call = p.argmax(1), p.max(1)
        review = p_call < 0.7  # the rule the server used before calibration
    else:
        p = softmax(logits, cal.temperature)
        pred, p_call, review = decide_batch(logits, names, cal)
    wrong = pred != y
    stroke = y != n
    called_normal = pred == n
    missed = stroke & called_normal
    f1 = []
    for c in range(len(names)):
        tp, fp, fn = ((pred == c) & (y == c)).sum(), ((pred == c) & (y != c)).sum(), ((pred != c) & (y == c)).sum()
        f1.append(2 * tp / max(2 * tp + fp + fn, 1))
    r = lambda v: round(float(v), 4)  # noqa: E731
    return {
        "n": int(len(y)),
        "accuracy": r(1 - wrong.mean()),
        "macro_f1": r(np.mean(f1)),
        "recall": {names[c]: r(((pred == c) & (y == c)).sum() / max((y == c).sum(), 1)) for c in range(len(names))},
        "confusion": [[int(((y == a) & (pred == b)).sum()) for b in range(len(names))] for a in range(len(names))],
        "stroke_sensitivity": r((~called_normal[stroke]).mean()),
        "specificity": r(called_normal[~stroke].mean()),
        "missed_strokes": int(missed.sum()),
        "false_alarms": int((~called_normal & ~stroke).sum()),
        "ece": r(expected_calibration_error(p, y)),
        "review": {
            "flagged_pct": r(review.mean() * 100),
            "errors_caught": int((review & wrong).sum()),
            "errors_total": int(wrong.sum()),
            "error_rate_flagged_pct": r(wrong[review].mean() * 100) if review.any() else None,
            "error_rate_unflagged_pct": r(wrong[~review].mean() * 100) if (~review).any() else None,
            "missed_strokes_flagged": int((review & missed).sum()),
        },
    }


def choose_threshold(logits: np.ndarray, y: np.ndarray, names: list[str], temperature: float, min_spec: float) -> float:
    n = names.index(NORMAL)
    p_normal = softmax(logits, temperature)[:, n]
    stroke = y != n
    best: tuple[float, float, float] | None = None
    for t in np.round(np.arange(0.50, 0.995, 0.01), 2):
        sens, spec = (p_normal[stroke] < t).mean(), (p_normal[~stroke] >= t).mean()
        if spec + 1e-12 < min_spec:
            continue
        key = (sens, spec, -t)
        if best is None or key > best[:3]:
            best = (sens, spec, -t)
    if best is None:
        raise SystemExit(f"No threshold reaches specificity {min_spec} on validation; lower --min-specificity.")
    return float(-best[2])


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--name", default="baseline", help="training run name (train_scan_ct.py --name)")
    ap.add_argument("--min-specificity", type=float, default=0.95)
    ap.add_argument("--review-below", type=float, default=0.80)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args(argv)

    logits_path = DATA_DIR / f"{args.name}_logits.npz"
    meta_path = MODELS_DIR / f"brain_scan_{args.name}_meta.json"
    ckpt_path = MODELS_DIR / f"brain_scan_{args.name}.pt"
    for p in (logits_path, meta_path):
        if not p.exists():
            raise SystemExit(f"missing {p.relative_to(ROOT)}; train with train_scan_ct.py --name {args.name} first")
    data = np.load(logits_path)
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    names = class_names(meta)
    val_logits, val_y = data["val_logits"].astype(np.float64), data["val_y"]

    # ---- fit on validation only; nothing below this block may change these three numbers ----------------
    temperature = fit_temperature(val_logits, val_y)
    threshold = choose_threshold(val_logits, val_y, names, temperature, args.min_specificity)
    cal = Calibration(round(temperature, 4), threshold, args.review_below)

    block: dict[str, Any] = {
        "temperature": cal.temperature,
        "normal_threshold": cal.normal_threshold,
        "review_below": cal.review_below,
        "rule": (f"p = softmax(logits / T). Normal if p[Normal] >= normal_threshold, else the likelier stroke type. "
                 f"Needs review if the chosen label's p < review_below. Threshold chosen on validation for the highest "
                 f"stroke sensitivity with specificity >= {args.min_specificity}."),
        "fitted_on": "validation",
        "fitted_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "model_sha256": sha256(ckpt_path) if ckpt_path.exists() else None,
        "validation": {"before": metrics(val_logits, val_y, names, None), "after": metrics(val_logits, val_y, names, cal)},
    }
    # ---- test: read once, with the frozen rule ----------------------------------------------------------
    if "test_logits" in data.files:
        tl, ty = data["test_logits"].astype(np.float64), data["test_y"]
        block["test"] = {"before": metrics(tl, ty, names, None), "after": metrics(tl, ty, names, cal)}
    else:
        block["test"] = None  # run trained with --skip-test: no test numbers until the final run

    print(f"temperature {cal.temperature}  normal_threshold {cal.normal_threshold}  review_below {cal.review_below}")
    for split in ("validation", "test"):
        if not block.get(split):
            continue
        for stage in ("before", "after"):
            m = block[split][stage]
            rv = m["review"]
            print(f"{split:10s} {stage:6s} acc {m['accuracy']:.3f} F1 {m['macro_f1']:.3f} sens {m['stroke_sensitivity']:.3f} "
                  f"spec {m['specificity']:.3f} missed {m['missed_strokes']:3d} FA {m['false_alarms']:3d} ECE {m['ece']:.3f} | "
                  f"review {rv['flagged_pct']:.1f}% catches {rv['errors_caught']}/{rv['errors_total']} errors, "
                  f"{rv['missed_strokes_flagged']}/{m['missed_strokes']} missed strokes")

    if args.dry_run:
        return 0
    targets = [meta_path]
    live_ckpt = MODELS_DIR / "brain_scan_classifier.pt"
    live_meta = MODELS_DIR / "brain_scan_classifier_meta.json"
    if block["model_sha256"] and live_ckpt.exists() and live_meta.exists() and sha256(live_ckpt) == block["model_sha256"]:
        targets.append(live_meta)
    for path in targets:
        m = json.loads(path.read_text(encoding="utf-8"))
        m["calibration"] = block
        path.write_text(json.dumps(m, indent=2) + "\n", encoding="utf-8")
        print(f"wrote calibration into {path.relative_to(ROOT)}")
    if len(targets) == 1:
        print("(this run is not the model the server loads, so the server is unchanged)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
