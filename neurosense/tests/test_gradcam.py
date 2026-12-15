"""Grad-CAM heatmaps (plan tasks 9 and 10)."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pytest

torch = pytest.importorskip("torch")
from fastapi.testclient import TestClient  # noqa: E402
from PIL import Image  # noqa: E402

import server  # noqa: E402
import storage  # noqa: E402
from ml import gradcam  # noqa: E402

NAMES = ["Hemorrhagic Stroke", "Ischemic Stroke", "Normal"]
META = {"idx_to_class": {str(i): n for i, n in enumerate(NAMES)}, "img_size": 32, "n_classes": 3}


class Toy(torch.nn.Module):
    """features -> avgpool -> classifier, like EfficientNet. Class 0 is driven by brightness, class 2 by nothing."""

    def __init__(self):
        super().__init__()
        self.features = torch.nn.Conv2d(3, 2, kernel_size=1, bias=False)
        self.avgpool = torch.nn.AdaptiveAvgPool2d(1)
        self.classifier = torch.nn.Linear(2, 3, bias=False)
        with torch.no_grad():
            self.features.weight.zero_()
            self.features.weight[0, :, 0, 0] = 1.0   # channel 0 = brightness
            self.features.weight[1, :, 0, 0] = -1.0  # channel 1 = darkness
            self.classifier.weight.zero_()
            self.classifier.weight[0, 0] = 1.0       # Hemorrhagic: bright
            self.classifier.weight[1, 1] = 1.0       # Ischemic: dark
            # Normal (row 2) stays zero: no evidence anywhere


def bright_patch(row: slice, col: slice) -> torch.Tensor:
    x = torch.zeros(1, 3, 32, 32)
    x[:, :, row, col] = 1.0
    return x


def test_the_map_peaks_where_the_evidence_is():
    cam = gradcam.grad_cam(Toy(), bright_patch(slice(0, 8), slice(0, 8)), 0)
    assert cam.shape == (32, 32) and cam.max() == pytest.approx(1.0)
    assert cam[:8, :8].mean() > 5 * cam[16:, 16:].mean()
    cam2 = gradcam.grad_cam(Toy(), bright_patch(slice(24, 32), slice(24, 32)), 0)
    assert cam2[24:, 24:].mean() > 5 * cam2[:8, :8].mean()


def test_no_evidence_gives_an_empty_map():
    assert not gradcam.grad_cam(Toy(), bright_patch(slice(0, 8), slice(0, 8)), 2).any()


def test_the_shared_model_is_left_untouched():
    m = Toy().train()
    before = [p.detach().clone() for p in m.parameters()]
    gradcam.grad_cam(m, bright_patch(slice(0, 8), slice(0, 8)), 0)
    assert m.training is True  # mode restored
    assert all(p.grad is None for p in m.parameters())  # no gradients written into the model
    assert all(torch.equal(a, b) for a, b in zip(before, m.parameters()))
    assert not m._forward_hooks and not m.features._forward_hooks and not m.features._backward_hooks


def test_concurrent_requests_do_not_mix_up_results():
    m = Toy()
    inputs = [bright_patch(slice(r, r + 6), slice(c, c + 6)) for r in (0, 13, 26) for c in (0, 13, 26)] * 4
    alone = [gradcam.grad_cam(m, x, 0) for x in inputs]
    with ThreadPoolExecutor(8) as ex:
        together = list(ex.map(lambda x: gradcam.grad_cam(m, x, 0), inputs))
    assert all(np.allclose(a, b) for a, b in zip(alone, together))


def test_bad_arguments():
    with pytest.raises(ValueError):
        gradcam.grad_cam(Toy(), bright_patch(slice(0, 4), slice(0, 4)), 3)
    with pytest.raises(TypeError):
        gradcam.grad_cam(torch.nn.Linear(2, 2), torch.zeros(1, 2), 0)
    assert not gradcam.supports(torch.nn.Linear(2, 2)) and gradcam.supports(Toy())


def test_weak_responses_stay_transparent():
    view = Image.fromarray(np.full((32, 32), 90, np.uint8))
    out = np.asarray(gradcam.overlay(view, np.zeros((32, 32))))
    assert out.shape == (32, 32, 3) and (out == 90).all()
    hot = np.asarray(gradcam.overlay(view, np.ones((32, 32))))
    assert hot[..., 0].mean() > 90 and hot[..., 2].mean() < 90  # strongest response tints red


def test_a_map_of_another_size_is_resized():
    view = Image.fromarray(np.zeros((40, 50), np.uint8))
    assert gradcam.overlay(view, np.ones((8, 8))).size == (50, 40)


def test_explain_uses_the_model_input_view(tmp_path):
    p = tmp_path / "s.png"
    img = np.zeros((64, 64), np.uint8)
    img[8:24, 8:24] = 255
    Image.fromarray(img).save(p)
    overlay, cam = gradcam.explain(str(p), Toy(), META, "Hemorrhagic Stroke")
    assert overlay.size == (32, 32) and cam.shape == (32, 32)
    with pytest.raises(ValueError):
        gradcam.explain(str(p), Toy(), META, "Tumour")


# ---- endpoint --------------------------------------------------------------------------------------
@pytest.fixture()
def api(tmp_path, monkeypatch):
    s = storage.JsonStore(tmp_path / "data")
    scans = tmp_path / "data" / "scans"
    scans.mkdir(parents=True, exist_ok=True)  # JsonStore may already have made it
    monkeypatch.setattr(server, "store", s)
    monkeypatch.setattr(server, "BASE_DIR", tmp_path)
    monkeypatch.setattr(server, "SCANS_DIR", scans)
    monkeypatch.setattr(server, "_scan_model", Toy())
    monkeypatch.setattr(server, "_scan_metadata", META)
    monkeypatch.setattr(server, "_load_scan_model", lambda: None)
    server.HEATMAP_LIMIT.reset()

    def add(sid: str, label: str, pid: str = "alice", write_image: bool = True, path: str | None = None):
        img = scans / f"{sid}.png"
        if write_image:
            Image.fromarray(np.full((48, 48), 200, np.uint8)).save(img)
        s.save_scan(pid, {"scan_id": sid, "filename": "x.png", "path": path or img.relative_to(tmp_path).as_posix(),
                          "uploaded_at": "2026-01-01T00:00:00", "predicted_class": label, "confidence": 0.9})
    return TestClient(server.app), add


def test_heatmap_is_a_png_for_stroke_results(api):
    client, add = api
    add("s1", "Hemorrhagic Stroke")
    r = client.get("/api/scan/s1/heatmap", headers={"X-Patient-Id": "alice"})
    assert r.status_code == 200 and r.headers["content-type"] == "image/png" and r.content[:4] == b"\x89PNG"
    assert r.headers["cache-control"] == "no-store"


def test_no_heatmap_for_normal_results(api):
    client, add = api
    add("s2", "Normal")
    r = client.get("/api/scan/s2/heatmap", headers={"X-Patient-Id": "alice"})
    assert r.status_code == 404 and "stroke results" in r.json()["detail"]


def test_heatmaps_stay_with_their_patient(api):
    client, add = api
    add("s3", "Ischemic Stroke", pid="alice")
    assert client.get("/api/scan/s3/heatmap", headers={"X-Patient-Id": "bob"}).status_code == 404


@pytest.mark.parametrize("sid", ["nope", "..%2Fsecret", "x" * 70])
def test_unknown_or_malformed_ids(api, sid):
    client, _ = api
    assert client.get(f"/api/scan/{sid}/heatmap", headers={"X-Patient-Id": "alice"}).status_code == 404


def test_missing_or_escaping_image_paths(api):
    client, add = api
    add("s4", "Ischemic Stroke", write_image=False)
    add("s5", "Ischemic Stroke", write_image=False, path="../outside.png")
    for sid in ("s4", "s5"):
        assert client.get(f"/api/scan/{sid}/heatmap", headers={"X-Patient-Id": "alice"}).status_code == 404


def test_no_model_means_503(api, monkeypatch):
    client, add = api
    add("s6", "Hemorrhagic Stroke")
    monkeypatch.setattr(server, "_scan_model", None)
    assert client.get("/api/scan/s6/heatmap", headers={"X-Patient-Id": "alice"}).status_code == 503


def test_heatmaps_are_rate_limited(api):
    client, add = api
    add("s7", "Hemorrhagic Stroke")
    codes = [client.get("/api/scan/s7/heatmap", headers={"X-Patient-Id": "alice"}).status_code for _ in range(61)]
    assert codes[:60] == [200] * 60 and codes[60] == 429


@pytest.mark.auth
def test_heatmap_needs_login(api):
    client, add = api
    add("s8", "Hemorrhagic Stroke")
    assert client.get("/api/scan/s8/heatmap").status_code == 401


# The single crop drifts when the resized long edge minus 1.1*size is odd (Python rounds halves to even):
# (300, 520) -> 121 px long edge at size 64, (400, 536) -> 565 px at size 384. Square images never drift.
@pytest.mark.parametrize("shape, size", [((300, 520), 64), ((520, 300), 64), ((400, 536), 384), ((536, 400), 384), ((300, 300), 256)])
def test_server_preprocessing_matches_training(tmp_path, shape, size):
    """Training crops twice (to 1.1*size, then size); one crop lands a pixel off on non-square images."""
    from torchvision.transforms import v2

    from ml.brain_scan_pipeline import prepare_input

    arr = np.random.default_rng(0).integers(0, 256, shape, dtype=np.uint8)
    path = tmp_path / "s.png"
    Image.fromarray(arr).save(path)
    _, view = prepare_input(str(path), {"img_size": size})
    side = int(size * 1.1)
    cached = v2.CenterCrop(side)(v2.Resize(side)(Image.fromarray(arr)))   # train_scan_ct.build_cache
    trained = v2.CenterCrop(size)(torch.from_numpy(np.asarray(cached))[None])[0].numpy()  # evaluation transform
    assert np.array_equal(np.asarray(view)[..., 0], trained)
