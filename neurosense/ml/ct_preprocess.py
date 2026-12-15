"""
Shared CT preprocessing, used by train_scan_ct.py and ml/brain_scan_pipeline.py so training and the server
see identical pixels.

The Kaggle stroke CT set contains 65 images (all stroke, none normal) with a small magenta "F" stamp burned in
at the bottom right. A classifier could learn "stamp present -> stroke" instead of anything medical, so the stamp
is inpainted away. Only a *tiny* amount of saturated colour is treated as a stamp; a genuinely colour image is
returned untouched rather than mangled.
"""
from __future__ import annotations

import cv2
import numpy as np

MAX_STAMP_FRACTION = 0.005  # a stamp is a few hundred pixels; the real ones are ~0.1% of the image
_DILATE = np.ones((5, 5), np.uint8)  # also covers anti-aliased stamp edges


def coloured_fraction(rgb: np.ndarray) -> float:
    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    return float(((r != g) | (r != b)).mean())


def remove_color_marks(rgb: np.ndarray) -> np.ndarray:
    """rgb: uint8 [H, W, 3]. Returns uint8 [H, W, 3]; unchanged unless a small colour stamp is found."""
    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    coloured = (r != g) | (r != b)
    frac = float(coloured.mean())
    if frac == 0.0 or frac > MAX_STAMP_FRACTION:
        return rgb
    mask = cv2.dilate(coloured.astype(np.uint8), _DILATE)
    gray = cv2.inpaint(np.ascontiguousarray(r), mask, 3, cv2.INPAINT_TELEA)
    return np.stack([gray, gray, gray], axis=-1)
