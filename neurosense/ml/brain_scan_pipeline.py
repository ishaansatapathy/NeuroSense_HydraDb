"""
Inference path for brain MRI classification — must stay aligned with server._classify_scan.
"""
from __future__ import annotations

import random
from pathlib import Path
from typing import Any

import numpy as np

from .brain_region_rules import build_brain_region_for_prediction
from .ct_gate import assess_path
from .ct_preprocess import remove_color_marks
from .scan_calibration import Calibration, decide

import torch
import torch.nn.functional as F
from PIL import Image
from torchvision import transforms


def is_likely_medical_image(image_path: str) -> tuple[bool, str]:
    """Reject unreadable, tiny, colour, blank or document-like images before classification (ml/ct_gate.py)."""
    result = assess_path(image_path)
    return result.ok, result.reason


def _class_name_from_meta(metadata: dict[str, Any] | None, idx: int, n_classes: int) -> str:
    if not metadata:
        return f"class_{idx}"
    m = metadata.get("idx_to_class") or {}
    name = m.get(str(idx))
    if name is not None:
        return str(name)
    name = m.get(idx)  # type: ignore[arg-type]
    if name is not None:
        return str(name)
    c2i = metadata.get("class_to_idx") or {}
    for label, j in c2i.items():
        if int(j) == idx:
            return str(label)
    return f"class_{idx}"


def _to_api_prediction_label(trained_class_name: str) -> str:
    """Compact labels for API / UI (matches server._api_to_legacy expectations)."""
    c = trained_class_name.strip()
    if c == "Hemorrhagic Stroke":
        return "Hemorrhagic"
    if c == "Ischemic Stroke":
        return "Ischemic"
    if c == "Normal":
        return "Normal"
    return c


def _dummy_run(metadata: dict[str, Any] | None, image_path: str) -> dict[str, Any]:
    n = 3
    if metadata and metadata.get("n_classes"):
        n = int(metadata["n_classes"])
    raw_labels = [_class_name_from_meta(metadata, i, n) for i in range(n)]
    import hashlib
    # Seeded by file content so re-uploading the same scan gives the same placeholder answer.
    seed = int(hashlib.sha1(Path(image_path).read_bytes()).hexdigest()[:8], 16)
    rng = random.Random(seed)
    probs = [rng.random() for _ in range(n)]
    s = sum(probs) or 1.0
    probs = [p / s for p in probs]
    ranked = sorted(enumerate(probs), key=lambda x: -x[1])
    top_predictions = [{"label": raw_labels[i], "probability": float(p)} for i, p in ranked]
    best_i, best_p = ranked[0]
    api = _to_api_prediction_label(raw_labels[best_i])
    return {
        "prediction": api,
        "confidence": float(best_p),
        "raw_prediction": raw_labels[best_i],
        "top_predictions": top_predictions,
        "uncertain": best_p < 0.7,
    }


def prepare_input(image_path: str, metadata: dict[str, Any] | None) -> tuple["torch.Tensor", Image.Image]:
    """
    The network input [1, 3, S, S] and the RGB view it was made from (what the model actually sees).
    Matches train_scan_ct.py validation: resize the shortest edge to 1.1*S, centre crop 1.1*S then S, ImageNet normalisation,
    after removing burned-in colour stamps (a no-op for ordinary images).
    """
    img_size = int((metadata or {}).get("img_size", 224))
    with Image.open(image_path) as raw:
        im = raw.convert("RGB")
    im = Image.fromarray(remove_color_marks(np.asarray(im)))
    side = int(img_size * 1.1)
    # Two crops, exactly as training (train_scan_ct.build_cache crops to `side`, then evaluation crops to img_size):
    # a single crop can land one pixel off on non-square images, which measurably changed some predictions.
    view = transforms.CenterCrop(img_size)(transforms.CenterCrop(side)(transforms.Resize(side)(im)))
    to_net = transforms.Compose([
        transforms.ToTensor(),
        transforms.Normalize(mean=[0.485, 0.456, 0.406], std=[0.229, 0.224, 0.225]),
    ])
    return to_net(view).unsqueeze(0), view


def run_classification(
    image_path: str,
    model: Any,
    metadata: dict[str, Any] | None,
) -> dict[str, Any]:
    """
    Returns keys used by server._classify_scan:
    prediction, confidence, raw_prediction (optional), top_predictions, uncertain (optional).
    """
    if model is None:
        return _dummy_run(metadata, image_path)

    meta = metadata or {}
    x, _view = prepare_input(image_path, meta)

    device = next(model.parameters()).device
    x = x.to(device)

    with torch.no_grad():
        logits = model(x)
        probs = F.softmax(logits, dim=1).squeeze(0)

    p_list = probs.cpu().tolist()
    n_classes = len(p_list)

    raw_labels = [_class_name_from_meta(meta, i, n_classes) for i in range(n_classes)]
    cal = Calibration.from_meta(meta)
    if cal is not None and "Normal" in raw_labels:
        d = decide(p_list, raw_labels, cal)
        ranked_cal = sorted(d["probabilities"].items(), key=lambda kv: -kv[1])
        return {
            "prediction": _to_api_prediction_label(d["label"]),
            "confidence": d["p_label"],
            "raw_prediction": d["label"],
            "top_predictions": [{"label": k, "probability": float(v)} for k, v in ranked_cal],
            "uncertain": d["needs_review"],
            "p_stroke": d["p_stroke"],
            "screened_in": d["screened_in"],
            "calibrated": True,
            "review_below": cal.review_below,
        }

    # No calibration in the meta (an older or freshly trained model): plain argmax, as before.
    ranked = sorted(enumerate(p_list), key=lambda x: -x[1])
    top_predictions = [{"label": raw_labels[i], "probability": float(p)} for i, p in ranked]

    best_i = ranked[0][0]
    best_p = float(ranked[0][1])
    api = _to_api_prediction_label(raw_labels[best_i])

    return {
        "prediction": api,
        "confidence": best_p,
        "raw_prediction": raw_labels[best_i],
        "top_predictions": top_predictions,
        "uncertain": best_p < 0.7,
    }
