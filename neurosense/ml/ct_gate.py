"""
Input gate: is this upload plausibly a head CT slice? Runs before the classifier so a selfie, screenshot or
document never gets a stroke / normal verdict.

Thresholds were measured on the 6,831 images of the Kaggle stroke CT set and checked against photos, a logo,
documents and synthetic images (see tests/test_ct_gate.py). Every real CT in that set is perfectly gray with a
black border, so the rules are simple and explainable rather than learned.

Limits, stated plainly:
  * The margins come from ONE dataset. A CT from another scanner or an unusual window could be rejected.
  * Other grayscale medical images (chest X-ray, MRI) have no negatives here and may pass. This gate filters
    obvious non-scans; it is not a modality classifier.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
from PIL import Image

from .ct_preprocess import remove_color_marks

SIDE = 128
MIN_EDGE = 48

# check name -> (low, high); None means unbounded on that side
THRESHOLDS: dict[str, tuple[float | None, float | None]] = {
    "colour_fraction": (None, 0.02),     # real CT: exactly 0 (observed max 0.000)
    "border_median": (None, 20.0),       # real CT: 0 (dark border); photos/documents are much brighter
    "dark_fraction": (0.25, 0.96),       # real CT: 0.34 to 0.94
    "bright_fraction": (0.012, None),    # real CT: >= 0.019 (skull rim); gray photos fall below
    "contrast": (30.0, None),            # real CT: >= 44; blank / near-uniform images fall below
    "aspect": (0.5, 2.0),                # real CT: 0.65 to 1.19
}

REASONS = {
    "colour_fraction": "This looks like a colour photo or screenshot, not a grayscale CT scan.",
    "border_median": "The image background is not dark like a CT slice.",
    "dark_fraction": "The image does not have the dark surround of a head CT slice.",
    "bright_fraction": "The image does not show a skull-like bright outline.",
    "contrast": "The image is almost blank or has too little contrast to be a CT slice.",
    "aspect": "The image shape is unusual for a CT slice.",
}

_RING = np.zeros((SIDE, SIDE), bool)
_k = int(SIDE * 0.08)
_RING[:_k] = _RING[-_k:] = True
_RING[:, :_k] = _RING[:, -_k:] = True


@dataclass
class GateResult:
    ok: bool
    reason: str = ""
    failed: list[str] = field(default_factory=list)
    features: dict[str, float] = field(default_factory=dict)


def _to_rgb_uint8(im: Image.Image) -> np.ndarray:
    """16-bit and float modes must be rescaled, or convert('RGB') clips them to white."""
    if im.mode in ("I;16", "I;16L", "I;16B", "I", "F"):
        a = np.asarray(im, dtype=np.float64)
        lo, hi = float(a.min()), float(a.max())
        a = (a - lo) / (hi - lo) * 255.0 if hi > lo else np.zeros_like(a)
        return np.repeat(a.astype(np.uint8)[..., None], 3, axis=2)
    return np.asarray(im.convert("RGB"))


def image_features(im: Image.Image) -> dict[str, float]:
    w, h = im.size
    rgb = remove_color_marks(_to_rgb_uint8(im))  # a small stamp must not count as "colour"
    small = np.asarray(Image.fromarray(rgb).resize((SIDE, SIDE), Image.BILINEAR)).astype(np.float32)
    gray = small.mean(axis=2)
    return {
        "colour_fraction": float(((small.max(axis=2) - small.min(axis=2)) > 20).mean()),
        "border_median": float(np.median(gray[_RING])),
        "dark_fraction": float((gray < 25).mean()),
        "bright_fraction": float((gray > 200).mean()),
        "contrast": float(gray.std()),
        "aspect": w / h,
    }


def assess_image(im: Image.Image) -> GateResult:
    w, h = im.size
    if min(w, h) < MIN_EDGE:
        return GateResult(False, "Image dimensions too small for analysis.", ["size"])
    feats = image_features(im)
    failed = [
        name
        for name, (lo, hi) in THRESHOLDS.items()
        if (lo is not None and feats[name] < lo) or (hi is not None and feats[name] > hi)
    ]
    if failed:
        return GateResult(False, REASONS[failed[0]], failed, feats)
    return GateResult(True, "", [], feats)


def assess_path(path: str) -> GateResult:
    try:
        with Image.open(path) as im:
            im.seek(0)  # animated formats: first frame only
            im.load()
            return assess_image(im)
    except Exception as e:  # unreadable, truncated, decompression bomb, unsupported format
        return GateResult(False, f"Could not open image: {type(e).__name__}", ["unreadable"])
