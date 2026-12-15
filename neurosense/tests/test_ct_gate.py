"""
Input-gate tests: obvious non-scans are rejected, real CT slices (with and without the colour stamp) pass.
Real-image tests skip when the Kaggle data has not been downloaded.
"""
from __future__ import annotations

import random
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from PIL import Image, ImageDraw

from ml.brain_scan_pipeline import is_likely_medical_image
from ml.ct_gate import assess_image, assess_path

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "data" / "processed" / "stroke_ct" / "manifest.csv"
needs_data = pytest.mark.skipif(not MANIFEST.exists(), reason="stroke CT dataset not prepared")


def _real_paths(n_per_class: int = 30) -> list[Path]:
    df = pd.read_csv(MANIFEST)
    df = df[df["split"].isin(["train", "val", "test"])]
    return [ROOT / p for _, g in df.groupby("label") for p in g["path"].sample(n_per_class, random_state=0)]


def _gray(a: np.ndarray) -> Image.Image:
    return Image.fromarray(a.astype(np.uint8))


@pytest.fixture(scope="module")
def sample_photos() -> dict[str, Image.Image]:
    from sklearn.datasets import load_sample_images

    d = load_sample_images()
    return {Path(f).name: Image.fromarray(img) for f, img in zip(d.filenames, d.images)}


# ---- must be rejected -----------------------------------------------------------------------------
def test_rejects_blank_and_uniform_images():
    for name, im in {
        "white": Image.new("RGB", (512, 512), "white"),
        "black": Image.new("RGB", (512, 512), "black"),
        "gray": Image.new("L", (512, 512), 128),
    }.items():
        assert not assess_image(im).ok, name


def test_rejects_noise_gradient_checkerboard():
    rng = np.random.default_rng(0)
    cases = {
        "noise": _gray(rng.integers(0, 255, (512, 512))),
        "gradient": _gray(np.tile(np.linspace(0, 255, 512), (512, 1))),
        "checker": _gray(((np.indices((512, 512)).sum(0) // 32) % 2) * 255),
    }
    for name, im in cases.items():
        assert not assess_image(im).ok, name


def test_rejects_text_document():
    doc = Image.new("L", (600, 800), 255)
    d = ImageDraw.Draw(doc)
    for i in range(40):
        d.text((30, 20 + i * 18), f"Patient report line {i} findings: no acute abnormality", fill=0)
    result = assess_image(doc)
    assert not result.ok and result.reason


def test_rejects_colour_and_grayscale_photos(sample_photos):
    for name, im in sample_photos.items():
        assert not assess_image(im).ok, name
        assert not assess_image(im.convert("L")).ok, name + " (gray)"


def test_colour_photo_reason_mentions_colour(sample_photos):
    result = assess_image(next(iter(sample_photos.values())))
    assert "colour" in result.failed[0]


def test_rejects_tiny_image():
    result = assess_image(Image.new("L", (20, 20), 0))
    assert not result.ok and "small" in result.reason


def test_unreadable_files_are_rejected_not_raised(tmp_path):
    garbage = tmp_path / "x.png"
    garbage.write_bytes(b"this is not an image")
    assert not assess_path(str(garbage)).ok
    assert not assess_path(str(tmp_path / "missing.png")).ok
    ok, reason = is_likely_medical_image(str(garbage))
    assert ok is False and reason.startswith("Could not open")


def test_sixteen_bit_image_does_not_crash():
    a = (np.random.default_rng(1).integers(0, 65535, (256, 256))).astype(np.uint16)
    assess_image(Image.fromarray(a))  # any verdict is fine; it must not raise


@needs_data
def test_rejects_grayscale_pose_photo():
    photos = sorted((ROOT / "reference_photos").glob("*.jp*g"))  # local only, git-ignored
    if not photos:
        pytest.skip("no pose photos available")
    assert not assess_path(str(photos[0])).ok
    assert not assess_image(Image.open(photos[0]).convert("L")).ok


# ---- must pass ------------------------------------------------------------------------------------
@needs_data
def test_real_ct_slices_pass():
    failures = [(p.name, assess_path(str(p)).failed) for p in _real_paths() if not assess_path(str(p)).ok]
    assert not failures, failures


@needs_data
def test_stamped_ct_still_passes():
    path = random.Random(0).choice(_real_paths())
    arr = np.asarray(Image.open(path).convert("RGB")).copy()
    arr[420:432, 460:472] = (255, 0, 255)  # stand-in for the burned-in magenta stamp
    assert assess_image(Image.fromarray(arr)).ok


@needs_data
def test_jpeg_recompression_of_ct_still_passes(tmp_path):
    for i, path in enumerate(_real_paths(n_per_class=5)):
        out = tmp_path / f"{i}.jpg"
        Image.open(path).convert("RGB").save(out, quality=80)
        assert assess_path(str(out)).ok, path.name
