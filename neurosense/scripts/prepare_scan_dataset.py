"""
Prepare the Kaggle stroke CT dataset for training (plan tasks 2 and 3).

The dataset has no patient IDs (DICOM headers are anonymised), and consecutive slices from one scan are
near-identical, so a random split leaks. This script:
  1. indexes PNGs per class, drops unreadable / blank images and exact duplicates
  2. groups near-identical same-class slices (cosine similarity of 64x64 thumbnails >= GROUP_THRESHOLD)
  3. splits train/val/test by group, stratified by class, so a group never straddles two splits
  4. measures how independent the dataset's own "External_Test" folder really is

Output (data/processed/stroke_ct/): manifest.csv, report.json
Run:  python scripts/prepare_scan_dataset.py
"""
from __future__ import annotations

import hashlib
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd
from PIL import Image
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from sklearn.model_selection import StratifiedGroupKFold

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import settings  # noqa: E402

ROOT = settings.BASE_DIR / "data" / "raw" / "brain-stroke-ct-dataset" / "Brain_Stroke_CT_Dataset"
OUT_DIR = settings.BASE_DIR / "data" / "processed" / "stroke_ct"
CLASS_DIRS = {"Normal": "Normal", "Bleeding": "Hemorrhagic Stroke", "Ischemia": "Ischemic Stroke"}

THUMB = 64
# 0.95 gave small groups (largest 35 of 6.6k). At 0.90 one chain swallowed ~20% of the data.
GROUP_THRESHOLD = 0.95
FOLDS = 20
FOLD_SPLIT = {"train": 14, "val": 3, "test": 3}  # 70 / 15 / 15
BLANK_STD = 2.0
SEED = 42


def sha1(path: Path) -> str:
    return hashlib.sha1(path.read_bytes()).hexdigest()


def load_thumb(path: Path) -> np.ndarray | None:
    try:
        with Image.open(path) as im:
            im = im.convert("L")
            full_std = float(np.asarray(im.resize((128, 128)), dtype=np.float32).std())
            if full_std < BLANK_STD:
                return None
            return np.asarray(im.resize((THUMB, THUMB), Image.BILINEAR), dtype=np.float32).ravel()
    except Exception:
        return None


def normalise(x: np.ndarray) -> np.ndarray:
    x = x - x.mean(1, keepdims=True)
    return (x / (np.linalg.norm(x, axis=1, keepdims=True) + 1e-8)).astype(np.float32)


def main() -> None:
    if not ROOT.exists():
        raise SystemExit(f"Dataset not found at {ROOT}. Run scripts/download_dataset.py first.")

    rows = []
    for folder, label in CLASS_DIRS.items():
        for p in sorted((ROOT / folder / "PNG").glob("*.png")):
            rows.append({"path": p, "label": label, "source": folder})
    ext_labels = pd.read_csv(ROOT / "External_Test" / "labels.csv").set_index("image_id")["Stroke"]
    for p in sorted((ROOT / "External_Test" / "PNG").glob("*.png")):
        stroke = int(ext_labels.get(int(p.stem), -1))
        rows.append({"path": p, "label": {0: "Normal", 1: "Stroke"}.get(stroke, "Unknown"), "source": "External_Test"})
    df = pd.DataFrame(rows)
    print(f"[prepare] indexed {len(df)} PNGs")

    with ThreadPoolExecutor(8) as ex:
        thumbs = list(ex.map(load_thumb, df["path"]))
        hashes = list(ex.map(sha1, df["path"]))
    df["sha1"] = hashes
    df["ok"] = [t is not None for t in thumbs]
    dropped_bad = int((~df["ok"]).sum())

    in_train_pool = df["source"] != "External_Test"
    dup = df.duplicated("sha1", keep="first") & in_train_pool
    dropped_dup = int(dup.sum())
    keep = df["ok"] & ~dup
    print(f"[prepare] dropped {dropped_bad} unreadable/blank, {dropped_dup} exact duplicates")

    df = df[keep].reset_index(drop=True)
    X = normalise(np.stack([t for t, k in zip(thumbs, keep) if k]))

    pool = (df["source"] != "External_Test").to_numpy()
    Xp, labels_p = X[pool], df.loc[pool, "label"].to_numpy()
    S = Xp @ Xp.T
    np.fill_diagonal(S, -1)
    # Only same-class pairs are linked: a stroke slice and a normal slice are never the same scan.
    r, c = np.where((S >= GROUP_THRESHOLD) & (labels_p[:, None] == labels_p[None, :]))
    n_groups, group = connected_components(coo_matrix((np.ones(len(r)), (r, c)), shape=S.shape), directed=False)
    sizes = np.bincount(group)
    print(f"[prepare] {n_groups} groups, largest {sizes.max()} images, {(sizes == 1).sum()} singletons")

    sgkf = StratifiedGroupKFold(n_splits=FOLDS, shuffle=True, random_state=SEED)
    fold = np.empty(len(labels_p), dtype=int)
    for k, (_, test_idx) in enumerate(sgkf.split(np.zeros(len(labels_p)), labels_p, group)):
        fold[test_idx] = k
    order = ["train"] * FOLD_SPLIT["train"] + ["val"] * FOLD_SPLIT["val"] + ["test"] * FOLD_SPLIT["test"]
    split_p = np.array([order[f] for f in fold])

    df["group"] = -1
    df["split"] = "external"
    df.loc[pool, "group"] = group
    df.loc[pool, "split"] = split_p

    # Leakage audit across splits (same-class pairs are 0 by construction; cross-class is informational).
    train_mask = split_p == "train"
    audit = {}
    for name in ("val", "test"):
        m = split_p == name
        nn = (Xp[m] @ Xp[train_mask].T).max(1)
        audit[name] = {
            "nn_sim_to_train_median": round(float(np.median(nn)), 3),
            "share_ge_0.90": round(float((nn >= 0.90).mean()), 3),
            "share_ge_0.95": round(float((nn >= 0.95).mean()), 3),
        }

    # How independent is the dataset's own External_Test? Compare its neighbours in the training pool.
    ext = (df["source"] == "External_Test").to_numpy()
    nn_ext = (X[ext] @ Xp.T).max(1)
    external = {
        "images": int(ext.sum()),
        "nn_sim_to_pool_median": round(float(np.median(nn_ext)), 3),
        "share_ge_0.95": round(float((nn_ext >= 0.95).mean()), 3),
        "note": "labels are stroke/no-stroke only; subtype unknown",
    }
    df.loc[ext, "near_pool_dup"] = nn_ext >= GROUP_THRESHOLD

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out = df.drop(columns=["ok"]).copy()
    out["path"] = out["path"].map(lambda p: str(Path(p).relative_to(settings.BASE_DIR)).replace("\\", "/"))
    out.to_csv(OUT_DIR / "manifest.csv", index=False)

    counts = df.groupby(["split", "label"]).size().unstack(fill_value=0)
    report = {
        "threshold": GROUP_THRESHOLD,
        "dropped_unreadable_or_blank": dropped_bad,
        "dropped_exact_duplicates": dropped_dup,
        "groups": int(n_groups),
        "largest_group": int(sizes.max()),
        "split_counts": json.loads(counts.to_json()),
        "leakage_audit_vs_train": audit,
        "external_test": external,
        "limitation": (
            "Groups are inferred from image similarity, not patient IDs. Slices of the same patient far apart "
            "in the skull can still land in different splits, so test scores remain optimistic."
        ),
    }
    (OUT_DIR / "report.json").write_text(json.dumps(report, indent=2))
    print(counts.to_string())
    print(json.dumps({k: report[k] for k in ("leakage_audit_vs_train", "external_test")}, indent=2))
    print(f"[prepare] wrote {OUT_DIR / 'manifest.csv'}")


if __name__ == "__main__":
    main()
