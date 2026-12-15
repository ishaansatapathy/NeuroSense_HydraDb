"""
Download a Kaggle dataset into data/raw/<dataset-name>/ and print per-folder image counts.

Usage:
    python scripts/download_dataset.py                 # uses KAGGLE_DATASET from .env
    python scripts/download_dataset.py owner/dataset   # or pass it explicitly
"""
from __future__ import annotations

import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import settings  # noqa: E402  (must load .env before the Kaggle SDK is imported)

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".bmp", ".tif", ".tiff", ".dcm"}
RAW_DIR = settings.BASE_DIR / "data" / "raw"


def main() -> None:
    slug = sys.argv[1] if len(sys.argv) > 1 else settings.get("KAGGLE_DATASET", settings.DEFAULT_KAGGLE_DATASET)
    if "/" not in slug:
        raise SystemExit("Dataset must look like owner/dataset-name")
    settings.require("KAGGLE_API_TOKEN")

    from kaggle.api.kaggle_api_extended import KaggleApi

    api = KaggleApi()
    api.authenticate()

    target = RAW_DIR / slug.split("/", 1)[1]
    target.mkdir(parents=True, exist_ok=True)
    print(f"[download] {slug} -> {target}")
    api.dataset_download_files(slug, path=str(target), unzip=True, quiet=False)

    counts = Counter(p.parent.relative_to(target) for p in target.rglob("*") if p.suffix.lower() in IMAGE_EXTS)
    total = sum(counts.values())
    print(f"[download] {total} images in {len(counts)} folders")
    for folder, n in sorted(counts.items(), key=lambda kv: -kv[1])[:20]:
        print(f"  {n:>6}  {folder}")


if __name__ == "__main__":
    main()
