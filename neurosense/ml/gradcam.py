"""
Grad-CAM for the scan classifier (plan task 9): which parts of the slice raised the model's score for a label.

Read the map as "where the evidence for this label came from", not as a lesion outline. It is coarse (an 8x8 grid
for a 256-pixel input, upsampled), it can highlight skull or scanner artefacts when the model relies on them, and it
explains the model, not the patient.

Thread safety: no hooks are registered on the shared model. The network's two halves are run explicitly
(features, then pooling and classifier), so concurrent requests cannot see each other's activations, and gradients
are taken with torch.autograd.grad so nothing is written into the model's parameters.
"""
from __future__ import annotations

from typing import Any

import numpy as np
from PIL import Image


def supports(model: Any) -> bool:
    """Torchvision EfficientNet-style models: features -> avgpool -> classifier."""
    return all(hasattr(model, a) for a in ("features", "avgpool", "classifier"))


def grad_cam(model: Any, x: "torch.Tensor", class_idx: int) -> np.ndarray:
    """Heatmap in [0, 1] at the input's height and width for `class_idx`. All zeros if nothing raised the score."""
    import torch
    import torch.nn.functional as F

    if not supports(model):
        raise TypeError("model has no features/avgpool/classifier stages")
    was_training = model.training
    model.eval()
    try:
        x = x.to(next(model.parameters()).device)
        with torch.enable_grad():
            acts = model.features(x)                      # [1, C, h, w]
            logits = model.classifier(torch.flatten(model.avgpool(acts), 1))
            if not 0 <= class_idx < logits.shape[1]:
                raise ValueError(f"class_idx {class_idx} out of range")
            (grads,) = torch.autograd.grad(logits[0, class_idx], acts)
        weights = grads.mean(dim=(2, 3), keepdim=True)   # importance of each channel
        cam = F.relu((weights * acts).sum(dim=1, keepdim=True))
        cam = F.interpolate(cam, size=x.shape[-2:], mode="bilinear", align_corners=False)[0, 0]
        cam = cam.detach().cpu().numpy().astype(np.float64)
    finally:
        model.train(was_training)
    top = cam.max()
    return cam / top if top > 0 else np.zeros_like(cam)


def _jet(v: np.ndarray) -> np.ndarray:
    """A blue-cyan-yellow-red colour map for values in [0, 1] -> uint8 RGB, without needing OpenCV."""
    r = np.clip(1.5 - np.abs(4 * v - 3), 0, 1)
    g = np.clip(1.5 - np.abs(4 * v - 2), 0, 1)
    b = np.clip(1.5 - np.abs(4 * v - 1), 0, 1)
    return (np.stack([r, g, b], axis=-1) * 255).astype(np.uint8)


def overlay(view: Image.Image, cam: np.ndarray, floor: float = 0.2, max_alpha: float = 0.6) -> Image.Image:
    """
    The heatmap blended over the grayscale slice. Weak responses (below `floor`) are left transparent so the
    anatomy stays readable, and opacity grows with strength.
    """
    base = np.asarray(view.convert("L").convert("RGB"), dtype=np.float64)
    if cam.shape != base.shape[:2]:
        cam = np.asarray(Image.fromarray((cam * 255).astype(np.uint8)).resize(view.size, Image.BILINEAR)) / 255.0
    alpha = (np.clip((cam - floor) / max(1 - floor, 1e-6), 0, 1) * max_alpha)[..., None]
    out = base * (1 - alpha) + _jet(cam).astype(np.float64) * alpha
    return Image.fromarray(out.round().clip(0, 255).astype(np.uint8))


def explain(image_path: str, model: Any, metadata: dict[str, Any] | None, label: str) -> tuple[Image.Image, np.ndarray]:
    """Overlay image and raw map for `label` (a class name from the model's metadata) on one scan file."""
    from .brain_scan_pipeline import _class_name_from_meta, prepare_input

    meta = metadata or {}
    n = int(meta.get("n_classes") or len(meta.get("idx_to_class") or {}) or 3)
    names = [_class_name_from_meta(meta, i, n) for i in range(n)]
    if label not in names:
        raise ValueError(f"unknown label {label!r}")
    x, view = prepare_input(image_path, meta)
    cam = grad_cam(model, x, names.index(label))
    return overlay(view, cam), cam
