"""
Turns the scan model's raw class probabilities into a decision the app can act on (plan task 12).

Three steps, all fitted on the VALIDATION split by scripts/calibrate_scan.py and stored in the model's meta JSON:

1. Temperature scaling. The model is under-confident (label smoothing + class weights), so raw probabilities are
   rescaled: p_cal ∝ p ** (1 / T). With logits this is softmax(logits / T); applying it to probabilities is the same
   thing, so inference code does not need the logits.
2. A screening threshold. Missing a stroke is worse than a false alarm, so the scan is called Normal only when the
   calibrated P(Normal) reaches `normal_threshold`; otherwise it is called the more likely stroke type.
3. A review flag when the calibrated probability of the call itself is below `review_below`.

What this cannot do: the model's missed strokes are mostly called Normal with HIGH confidence, so no confidence-based
flag catches them. A Normal result never rules out a stroke, and the app must say so.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Sequence

import numpy as np

NORMAL = "Normal"


@dataclass(frozen=True)
class Calibration:
    temperature: float
    normal_threshold: float
    review_below: float

    @classmethod
    def from_meta(cls, meta: dict[str, Any] | None) -> "Calibration | None":
        """None when the model has no (valid) calibration; the caller then keeps the plain argmax behaviour."""
        block = (meta or {}).get("calibration")
        if not isinstance(block, dict):
            return None
        try:
            cal = cls(float(block["temperature"]), float(block["normal_threshold"]), float(block["review_below"]))
        except (KeyError, TypeError, ValueError):
            return None
        ok = (0.05 <= cal.temperature <= 20 and 0 < cal.normal_threshold < 1 and 0 <= cal.review_below <= 1
              and all(math.isfinite(v) for v in (cal.temperature, cal.normal_threshold, cal.review_below)))
        return cal if ok else None


def softmax(logits: np.ndarray, temperature: float = 1.0) -> np.ndarray:
    z = np.asarray(logits, dtype=np.float64) / temperature
    z = z - z.max(axis=-1, keepdims=True)
    e = np.exp(z)
    return e / e.sum(axis=-1, keepdims=True)


def calibrate_probs(probs: Sequence[float] | np.ndarray, temperature: float) -> np.ndarray:
    """softmax(log p / T). Zero probabilities stay zero; the result always sums to 1."""
    p = np.clip(np.asarray(probs, dtype=np.float64), 1e-12, 1.0)
    return softmax(np.log(p), temperature)


def fit_temperature(logits: np.ndarray, labels: np.ndarray) -> float:
    """The T that minimises negative log-likelihood. A 1-D problem: a fine log-spaced grid, then a local refinement."""
    logits, labels = np.asarray(logits, dtype=np.float64), np.asarray(labels)
    if len(logits) == 0 or len(logits) != len(labels):
        raise ValueError("need matching, non-empty logits and labels")
    rows = np.arange(len(labels))

    def nll(t: float) -> float:
        return float(-np.log(softmax(logits, t)[rows, labels] + 1e-12).mean())

    grid = np.exp(np.linspace(math.log(0.05), math.log(20), 600))
    i = int(np.argmin([nll(t) for t in grid]))
    lo, hi = grid[max(i - 1, 0)], grid[min(i + 1, len(grid) - 1)]
    fine = np.linspace(lo, hi, 200)
    return float(fine[int(np.argmin([nll(t) for t in fine]))])


def expected_calibration_error(probs: np.ndarray, labels: np.ndarray, bins: int = 10) -> float:
    conf, pred = probs.max(axis=1), probs.argmax(axis=1)
    correct = pred == labels
    edges = np.linspace(0, 1, bins + 1)
    ece = 0.0
    for lo, hi in zip(edges[:-1], edges[1:]):
        m = (conf > lo) & (conf <= hi)
        if m.any():
            ece += m.mean() * abs(correct[m].mean() - conf[m].mean())
    return float(ece)


def decide(probs: Sequence[float] | np.ndarray, class_names: Sequence[str], cal: Calibration) -> dict[str, Any]:
    """
    One scan's decision from its RAW (uncalibrated) class probabilities.
    Returns the label, the calibrated probabilities, the probability of the label, and the review flag.
    """
    names = list(class_names)
    if NORMAL not in names or len(names) != len(probs) or len(names) < 2:
        raise ValueError(f"expected class names including {NORMAL!r}, one per probability")
    p = calibrate_probs(probs, cal.temperature)
    n = names.index(NORMAL)
    p_normal = float(p[n])
    if p_normal >= cal.normal_threshold:
        label_i = n
    else:
        others = [i for i in range(len(names)) if i != n]
        label_i = max(others, key=lambda i: p[i])
    p_label = float(p[label_i])
    return {
        "label": names[label_i],
        "probabilities": {names[i]: float(p[i]) for i in range(len(names))},
        "p_label": p_label,
        "p_stroke": 1.0 - p_normal,
        "needs_review": p_label < cal.review_below,
        # True when plain argmax would have said Normal but the screening threshold calls a stroke
        "screened_in": label_i != n and int(np.argmax(p)) == n,
    }


def decide_batch(logits: np.ndarray, class_names: Sequence[str], cal: Calibration) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Vectorised `decide` for evaluation: (predicted index, probability of the call, needs-review mask)."""
    names = list(class_names)
    n = names.index(NORMAL)
    p = softmax(logits, cal.temperature)
    others = np.array([i for i in range(len(names)) if i != n])
    stroke_pick = others[p[:, others].argmax(axis=1)]
    pred = np.where(p[:, n] >= cal.normal_threshold, n, stroke_pick)
    p_call = p[np.arange(len(p)), pred]
    return pred, p_call, p_call < cal.review_below
