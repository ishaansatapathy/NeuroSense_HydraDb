"""
Train the stroke CT classifier (Hemorrhagic / Ischemic / Normal) on the leak-resistant split produced by
scripts/prepare_scan_dataset.py.

Design rules:
  * Splits come from manifest.csv (group-aware). Nothing here re-splits the data.
  * Model selection uses validation macro-F1, never accuracy (Normal is ~67% of the data).
  * The test split is evaluated exactly once, at the end, on the saved best checkpoint.
  * Preprocessing at validation time matches ml/brain_scan_pipeline.py: Resize(1.1*size), CenterCrop(size), ImageNet norm.
  * Checkpoints are server-compatible (see server._load_scan_model). `--promote` is the only path that writes
    models/brain_scan_classifier.*, and it refuses weak models.

Usage:
    python train_scan_ct.py --smoke                  # ~1 minute pipeline check, writes models/brain_scan_smoke.*
    python train_scan_ct.py --name baseline          # full baseline run
    python train_scan_ct.py --name baseline --resume # continue after an interruption
    python train_scan_ct.py --name exp1 --skip-test  # experiment: validation only, test stays unseen
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import random
import shutil
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import torch
from PIL import Image
from sklearn.metrics import confusion_matrix, f1_score, precision_recall_fscore_support
from torch.utils.data import DataLoader, Dataset
from torchvision import models
from torchvision.transforms import v2

sys.path.insert(0, str(Path(__file__).resolve().parent))
import settings  # noqa: E402
from ml.ct_preprocess import coloured_fraction, remove_color_marks  # noqa: E402

BASE_DIR = settings.BASE_DIR
DATA_DIR = BASE_DIR / "data" / "processed" / "stroke_ct"
MODELS_DIR = BASE_DIR / "models"
DEFAULT_MANIFEST = DATA_DIR / "manifest.csv"

# Order must match models/brain_scan_classifier_meta.json (server maps index -> name from it).
CLASSES = ["Hemorrhagic Stroke", "Ischemic Stroke", "Normal"]
CLASS_TO_IDX = {c: i for i, c in enumerate(CLASSES)}
NORMAL_IDX = CLASS_TO_IDX["Normal"]
MEAN, STD = (0.485, 0.456, 0.406), (0.229, 0.224, 0.225)
PROMOTE_MIN_MACRO_F1 = 0.60


def log(msg: str = "") -> None:
    print(msg, flush=True)


def set_seed(seed: int) -> None:
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    torch.cuda.manual_seed_all(seed)


# --------------------------------------------------------------------------------------------------
# Data
# --------------------------------------------------------------------------------------------------
def load_manifest(path: Path) -> pd.DataFrame:
    if not path.exists():
        raise SystemExit(f"[data] {path} not found. Run: python scripts/prepare_scan_dataset.py")
    df = pd.read_csv(path)
    need = {"path", "label", "split"}
    if not need <= set(df.columns):
        raise SystemExit(f"[data] manifest is missing columns: {sorted(need - set(df.columns))}")
    missing = [p for p in df["path"] if not (BASE_DIR / p).exists()]
    if missing:
        raise SystemExit(
            f"[data] {len(missing)} manifest images are missing on disk (first: {missing[0]}). "
            "Re-run scripts/download_dataset.py and scripts/prepare_scan_dataset.py."
        )
    for split in ("train", "val", "test"):
        sub = df[df["split"] == split]
        absent = [c for c in CLASSES if (sub["label"] == c).sum() == 0]
        if absent:
            raise SystemExit(f"[data] split '{split}' has no samples for: {absent}")
    return df


def _sha1_file(path: Path) -> str:
    return hashlib.sha1(path.read_bytes()).hexdigest()


def build_cache(df: pd.DataFrame, manifest_path: Path, img_size: int) -> np.ndarray:
    """
    Decode every PNG once into a uint8 [N, S, S] array (S = 1.1*img_size), exactly as inference resizes.
    Grayscale storage is only valid if the RGB conversion has identical channels, which is verified.
    """
    side = int(img_size * 1.1)
    cache_path = DATA_DIR / f"cache_{side}.npy"
    sidecar = DATA_DIR / f"cache_{side}.json"
    key = {"manifest_sha1": _sha1_file(manifest_path), "rows": len(df), "side": side, "prep": "v2-stamp-removed"}
    if cache_path.exists() and sidecar.exists() and json.loads(sidecar.read_text()) == key:
        log(f"[data] using cached images {cache_path.name}")
        return np.load(cache_path)

    log(f"[data] decoding {len(df)} images to {side}x{side} (one-time)...")
    resize, crop = v2.Resize(side), v2.CenterCrop(side)
    non_gray: list[str] = []

    stamped = []

    def load(rel: str) -> np.ndarray:
        with Image.open(BASE_DIR / rel) as im:
            rgb = np.asarray(im.convert("RGB"))
        if coloured_fraction(rgb) > 0:
            stamped.append(rel)
        rgb = remove_color_marks(rgb)
        if coloured_fraction(rgb) > 0:  # colour too widespread to be a stamp; grayscale caching would alter it
            non_gray.append(rel)
        return np.asarray(crop(resize(Image.fromarray(rgb[..., 0]))), dtype=np.uint8)

    with ThreadPoolExecutor(8) as ex:
        arr = np.stack(list(ex.map(load, df["path"])))
    if non_gray:
        raise SystemExit(
            f"[data] {len(non_gray)} images have widespread colour (first: {non_gray[0]}); "
            "grayscale caching would change them. Aborting."
        )
    if stamped:
        labels = df.set_index("path").loc[stamped, "label"].value_counts().to_dict()
        log(f"[data] removed a colour stamp from {len(stamped)} images {labels}")
    tmp = cache_path.with_suffix(".tmp.npy")
    np.save(tmp, arr)
    tmp.replace(cache_path)
    sidecar.write_text(json.dumps(key))
    return arr


class CTDataset(Dataset):
    def __init__(self, images: torch.Tensor, labels: np.ndarray, tf: v2.Compose):
        self.images, self.labels, self.tf = images, labels, tf

    def __len__(self) -> int:
        return len(self.labels)

    def __getitem__(self, i: int):
        x = self.images[i].unsqueeze(0).repeat(3, 1, 1)
        return self.tf(x), int(self.labels[i])


def make_transforms(img_size: int) -> tuple[v2.Compose, v2.Compose]:
    to_float = v2.ToDtype(torch.float32, scale=True)
    norm = v2.Normalize(MEAN, STD)
    train = v2.Compose([
        to_float,
        v2.RandomResizedCrop(img_size, scale=(0.8, 1.0), ratio=(0.9, 1.1), antialias=True),
        v2.RandomHorizontalFlip(),
        v2.RandomRotation(10),
        v2.ColorJitter(brightness=0.15, contrast=0.15),
        norm,
    ])
    evaluate = v2.Compose([to_float, v2.CenterCrop(img_size), norm])
    return train, evaluate


# --------------------------------------------------------------------------------------------------
# Model
# --------------------------------------------------------------------------------------------------
def build_model(arch: str, n_classes: int, dropout: float, pretrained: bool):
    """Head layout (Dropout, Linear) must match server._build_scan_classifier or load_state_dict fails."""
    ctor = {
        "efficientnet_b0": (models.efficientnet_b0, models.EfficientNet_B0_Weights.IMAGENET1K_V1),
        "efficientnet_b1": (models.efficientnet_b1, models.EfficientNet_B1_Weights.IMAGENET1K_V1),
        "efficientnet_b2": (models.efficientnet_b2, models.EfficientNet_B2_Weights.IMAGENET1K_V1),
    }
    if arch not in ctor:
        raise SystemExit(f"[model] unsupported arch '{arch}'. Choose from {sorted(ctor)}")
    fn, weights = ctor[arch]
    try:
        m = fn(weights=weights if pretrained else None)
    except Exception as e:
        raise SystemExit(
            f"[model] could not load ImageNet weights ({type(e).__name__}: {e}).\n"
            "Check your internet connection, or pass --no-pretrained (much worse results)."
        )
    in_features = m.classifier[-1].in_features
    m.classifier = torch.nn.Sequential(torch.nn.Dropout(p=dropout, inplace=True), torch.nn.Linear(in_features, n_classes))
    return m


def set_backbone_trainable(model: torch.nn.Module, trainable: bool) -> None:
    for p in model.features.parameters():
        p.requires_grad = trainable


def lr_for_epoch(epoch: int, args: argparse.Namespace) -> float:
    if epoch < args.head_epochs:
        return args.lr_head
    t = epoch - args.head_epochs
    total = max(1, args.epochs - args.head_epochs)
    return 1e-6 + 0.5 * (args.lr - 1e-6) * (1 + math.cos(math.pi * t / total))


# --------------------------------------------------------------------------------------------------
# Train / evaluate
# --------------------------------------------------------------------------------------------------
def run_epoch(model, loader, device, criterion, optimizer, scaler, head_only: bool, use_amp: bool) -> dict[str, float]:
    model.train()
    if head_only:
        model.features.eval()  # keep frozen BatchNorm statistics from drifting
    total_loss = correct = seen = bad = 0
    for images, labels in loader:
        images, labels = images.to(device, non_blocking=True), labels.to(device, non_blocking=True)
        optimizer.zero_grad(set_to_none=True)
        with torch.autocast(device_type=device.type, dtype=torch.float16, enabled=use_amp):
            logits = model(images)
            loss = criterion(logits.float(), labels)
        if not torch.isfinite(loss):
            bad += 1
            if bad > 10:
                raise SystemExit("[train] loss became NaN/inf repeatedly. Lower --lr and retry.")
            continue
        scaler.scale(loss).backward()
        scaler.unscale_(optimizer)
        torch.nn.utils.clip_grad_norm_([p for p in model.parameters() if p.requires_grad], 1.0)
        scaler.step(optimizer)
        scaler.update()
        total_loss += loss.item() * images.size(0)
        correct += (logits.argmax(1) == labels).sum().item()
        seen += images.size(0)
    if seen == 0:
        raise SystemExit("[train] every batch produced a non-finite loss.")
    return {"loss": total_loss / seen, "acc": correct / seen}


@torch.no_grad()
def predict_logits(model, loader, device, use_amp: bool) -> tuple[np.ndarray, np.ndarray]:
    model.eval()
    out, ys = [], []
    for images, labels in loader:
        with torch.autocast(device_type=device.type, dtype=torch.float16, enabled=use_amp):
            logits = model(images.to(device, non_blocking=True))
        out.append(logits.float().cpu().numpy())
        ys.append(labels.numpy())
    return np.concatenate(out), np.concatenate(ys)


def softmax(z: np.ndarray) -> np.ndarray:
    z = z - z.max(1, keepdims=True)
    e = np.exp(z)
    return e / e.sum(1, keepdims=True)


def compute_metrics(logits: np.ndarray, y: np.ndarray) -> dict[str, Any]:
    probs = softmax(logits)
    pred = probs.argmax(1)
    labels = list(range(len(CLASSES)))
    p, r, f, s = precision_recall_fscore_support(y, pred, labels=labels, zero_division=0)
    stroke_true, stroke_pred = y != NORMAL_IDX, pred != NORMAL_IDX
    tp = int((stroke_true & stroke_pred).sum())
    tn = int((~stroke_true & ~stroke_pred).sum())
    fn = int((stroke_true & ~stroke_pred).sum())
    fp = int((~stroke_true & stroke_pred).sum())
    return {
        "n": int(len(y)),
        "accuracy": float((pred == y).mean()),
        "macro_f1": float(f1_score(y, pred, labels=labels, average="macro", zero_division=0)),
        "balanced_accuracy": float(r.mean()),
        "per_class": {
            c: {"precision": float(p[i]), "recall": float(r[i]), "f1": float(f[i]), "support": int(s[i])}
            for i, c in enumerate(CLASSES)
        },
        "confusion_matrix": {"labels": CLASSES, "rows_true_cols_pred": confusion_matrix(y, pred, labels=labels).tolist()},
        "stroke_vs_normal": {
            "sensitivity": tp / (tp + fn) if tp + fn else None,
            "specificity": tn / (tn + fp) if tn + fp else None,
            "missed_strokes": fn,
            "false_alarms": fp,
        },
    }


def evaluate_external(model, df: pd.DataFrame, images: np.ndarray, tf, device, args) -> dict[str, Any] | None:
    """Stroke-vs-normal only (the folder has no subtype). Reported on all rows and on the non-duplicate subset."""
    ext = df[(df["split"] == "external") & df["label"].isin(["Normal", "Stroke"])]
    if ext.empty:
        return None
    near = ext["near_pool_dup"].fillna(False).astype(bool) if "near_pool_dup" in ext else pd.Series(False, index=ext.index)
    result: dict[str, Any] = {}
    for name, rows in (("all", ext), ("not_near_duplicate", ext[~near.loc[ext.index]])):
        if rows.empty:
            continue
        ds = CTDataset(torch.from_numpy(images[rows.index.to_numpy()]), np.zeros(len(rows), dtype=int), tf)
        logits, _ = predict_logits(model, DataLoader(ds, batch_size=args.batch_size), device, use_amp=False)
        pred_stroke = softmax(logits).argmax(1) != NORMAL_IDX
        true_stroke = (rows["label"] == "Stroke").to_numpy()
        tp, fn = int((true_stroke & pred_stroke).sum()), int((true_stroke & ~pred_stroke).sum())
        tn, fp = int((~true_stroke & ~pred_stroke).sum()), int((~true_stroke & pred_stroke).sum())
        result[name] = {
            "n": int(len(rows)),
            "sensitivity": tp / (tp + fn) if tp + fn else None,
            "specificity": tn / (tn + fp) if tn + fp else None,
            "accuracy": (tp + tn) / len(rows),
        }
    return result


def atomic_torch_save(obj: Any, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    torch.save(obj, tmp)
    tmp.replace(path)


# --------------------------------------------------------------------------------------------------
def parse_args() -> argparse.Namespace:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--name", default="baseline")
    ap.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    ap.add_argument("--arch", default="efficientnet_b0")
    ap.add_argument("--img-size", type=int, default=256)
    ap.add_argument("--epochs", type=int, default=14, help="total, including --head-epochs")
    ap.add_argument("--head-epochs", type=int, default=2, help="epochs with the backbone frozen")
    ap.add_argument("--batch-size", type=int, default=32)
    ap.add_argument("--lr-head", type=float, default=1e-3)
    ap.add_argument("--lr", type=float, default=2e-4)
    ap.add_argument("--weight-decay", type=float, default=1e-2)
    ap.add_argument("--dropout", type=float, default=0.35)
    ap.add_argument("--label-smoothing", type=float, default=0.05)
    ap.add_argument("--patience", type=int, default=4, help="early stop after N epochs without val macro-F1 gain")
    ap.add_argument("--workers", type=int, default=0)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--resume", action="store_true")
    ap.add_argument("--no-pretrained", action="store_true")
    ap.add_argument("--smoke", action="store_true", help="tiny subset, 2 epochs, name forced to 'smoke'")
    ap.add_argument("--promote", action="store_true", help="copy result to models/brain_scan_classifier.* if good enough")
    ap.add_argument("--skip-test", action="store_true", help="experiments: report validation only, never touch test or external")
    args = ap.parse_args()
    if args.smoke:
        args.name, args.epochs, args.head_epochs, args.patience = "smoke", 2, 1, 99
    if args.promote and args.skip_test:
        raise SystemExit("--promote needs a test evaluation; drop --skip-test for the final run")
    if not 0 <= args.head_epochs < args.epochs:
        raise SystemExit("--head-epochs must be >= 0 and smaller than --epochs")
    if args.img_size < 64 or args.batch_size < 2:
        raise SystemExit("--img-size must be >= 64 and --batch-size >= 2")
    return args


def main() -> None:
    args = parse_args()
    set_seed(args.seed)
    t_start = time.time()

    use_cuda = torch.cuda.is_available()
    device = torch.device("cuda" if use_cuda else "cpu")
    if use_cuda:
        torch.backends.cudnn.benchmark = True
        log(f"[env] {torch.cuda.get_device_name(0)} | torch {torch.__version__}")
    else:
        log("[env] WARNING: no CUDA GPU found, training on CPU will be very slow. Try --smoke first.")
    use_amp = use_cuda

    df = load_manifest(args.manifest)
    if args.smoke:
        keep = []
        for (_, _), g in df[df["split"].isin(["train", "val", "test"])].groupby(["split", "label"]):
            keep.append(g.head(16))
        keep.append(df[df["split"] == "external"].head(40))
        df = pd.concat(keep)
    df = df.reset_index(drop=True)
    images = build_cache(df, args.manifest, args.img_size) if not args.smoke else None
    if args.smoke:
        # Smoke runs use a subset, so decode in memory and skip the shared on-disk cache.
        side = int(args.img_size * 1.1)
        resize, crop = v2.Resize(side), v2.CenterCrop(side)
        images = np.stack([
            np.asarray(
                crop(resize(Image.fromarray(remove_color_marks(np.asarray(Image.open(BASE_DIR / p).convert("RGB")))[..., 0]))),
                dtype=np.uint8,
            )
            for p in df["path"]
        ])

    y_all = df["label"].map(CLASS_TO_IDX).fillna(-1).astype(int).to_numpy()
    train_tf, eval_tf = make_transforms(args.img_size)

    def subset(split: str) -> np.ndarray:
        return np.where(df["split"].to_numpy() == split)[0]

    idx = {s: subset(s) for s in ("train", "val", "test")}
    imgs_t = torch.from_numpy(images)
    train_ds = CTDataset(imgs_t[idx["train"]], y_all[idx["train"]], train_tf)
    val_ds = CTDataset(imgs_t[idx["val"]], y_all[idx["val"]], eval_tf)
    loader_kw = dict(num_workers=args.workers, pin_memory=use_cuda, persistent_workers=args.workers > 0)
    train_loader = DataLoader(train_ds, batch_size=args.batch_size, shuffle=True, drop_last=len(train_ds) > args.batch_size, **loader_kw)
    val_loader = DataLoader(val_ds, batch_size=args.batch_size * 2, **loader_kw)

    counts = np.bincount(y_all[idx["train"]], minlength=len(CLASSES))
    weights = torch.tensor(counts.sum() / (len(CLASSES) * np.maximum(counts, 1)), dtype=torch.float32, device=device)
    log(f"[data] train {dict(zip(CLASSES, counts.tolist()))} | val {len(val_ds)} | test {len(idx['test'])}")
    log(f"[data] class weights {dict(zip(CLASSES, [round(float(w), 2) for w in weights]))}")
    criterion = torch.nn.CrossEntropyLoss(weight=weights, label_smoothing=args.label_smoothing)

    model = build_model(args.arch, len(CLASSES), args.dropout, pretrained=not args.no_pretrained).to(device)
    optimizer = torch.optim.AdamW(model.parameters(), lr=args.lr_head, weight_decay=args.weight_decay)
    scaler = torch.amp.GradScaler(device.type, enabled=use_amp)

    best_path = MODELS_DIR / f"brain_scan_{args.name}.pt"
    last_path = MODELS_DIR / f"brain_scan_{args.name}_last.pt"
    history_path = MODELS_DIR / f"brain_scan_{args.name}_history.csv"
    fingerprint = {"arch": args.arch, "img_size": args.img_size, "dropout": args.dropout, "classes": CLASSES}

    start_epoch, best_f1, best_epoch, stale, history = 0, -1.0, -1, 0, []
    if args.resume:
        if not last_path.exists():
            raise SystemExit(f"[resume] {last_path.name} not found; run without --resume first.")
        state = torch.load(last_path, map_location="cpu", weights_only=False)
        if state["fingerprint"] != fingerprint:
            raise SystemExit("[resume] checkpoint was trained with different arch/img-size/dropout/classes.")
        model.load_state_dict(state["model"])
        optimizer.load_state_dict(state["optimizer"])
        scaler.load_state_dict(state["scaler"])
        start_epoch, best_f1, best_epoch = state["epoch"] + 1, state["best_f1"], state["best_epoch"]
        stale, history = state["stale"], state["history"]
        log(f"[resume] continuing from epoch {start_epoch + 1}/{args.epochs}, best val macro-F1 {best_f1:.4f}")
    elif last_path.exists():
        log(f"[warn] {last_path.name} exists from an earlier run and will be overwritten. Use --resume to continue it.")

    log(f"[train] {args.arch} img={args.img_size} bs={args.batch_size} epochs={args.epochs} (head-only: {args.head_epochs})")
    try:
        for epoch in range(start_epoch, args.epochs):
            head_only = epoch < args.head_epochs
            set_backbone_trainable(model, not head_only)
            lr = lr_for_epoch(epoch, args)
            for g in optimizer.param_groups:
                g["lr"] = lr
            t0 = time.time()
            try:
                tr = run_epoch(model, train_loader, device, criterion, optimizer, scaler, head_only, use_amp)
            except torch.cuda.OutOfMemoryError:
                raise SystemExit("[train] GPU out of memory. Close other GPU programs or use --batch-size 16.")
            logits, y = predict_logits(model, val_loader, device, use_amp)
            val = compute_metrics(logits, y)
            val_loss = float(torch.nn.functional.cross_entropy(torch.from_numpy(logits), torch.from_numpy(y)))
            recalls = [val["per_class"][c]["recall"] for c in CLASSES]
            improved = val["macro_f1"] > best_f1 + 1e-4
            row = {
                "epoch": epoch + 1, "phase": "head" if head_only else "finetune", "lr": lr,
                "train_loss": tr["loss"], "train_acc": tr["acc"], "val_loss": val_loss,
                "val_acc": val["accuracy"], "val_macro_f1": val["macro_f1"],
                "recall_hem": recalls[0], "recall_isch": recalls[1], "recall_normal": recalls[2], "seconds": time.time() - t0,
            }
            history.append(row)
            log(
                f"  ep {epoch + 1:>2}/{args.epochs} [{row['phase']:<8}] lr={lr:.1e} "
                f"train loss {tr['loss']:.3f} acc {tr['acc']:.3f} | val loss {val_loss:.3f} acc {val['accuracy']:.3f} "
                f"F1 {val['macro_f1']:.3f} recall H/I/N {recalls[0]:.2f}/{recalls[1]:.2f}/{recalls[2]:.2f} "
                f"({row['seconds']:.0f}s){'  *best*' if improved else ''}"
            )
            if improved:
                best_f1, best_epoch, stale = val["macro_f1"], epoch + 1, 0
                atomic_torch_save({
                    "model_state_dict": model.state_dict(), "arch": args.arch, "img_size": args.img_size,
                    "classifier_dropout": args.dropout, "n_classes": len(CLASSES), "class_to_idx": CLASS_TO_IDX,
                    "epoch": epoch + 1, "val_macro_f1": best_f1,
                }, best_path)
            elif not head_only:
                stale += 1
            atomic_torch_save({
                "model": model.state_dict(), "optimizer": optimizer.state_dict(), "scaler": scaler.state_dict(),
                "epoch": epoch, "best_f1": best_f1, "best_epoch": best_epoch, "stale": stale, "history": history,
                "fingerprint": fingerprint,
            }, last_path)
            if stale >= args.patience:
                log(f"[train] early stop: no val macro-F1 gain for {args.patience} epochs")
                break
    except KeyboardInterrupt:
        log(f"\n[train] interrupted. Progress is saved; continue with:  python train_scan_ct.py --name {args.name} --resume")
        sys.exit(130)

    if not best_path.exists():
        raise SystemExit("[train] no checkpoint was produced.")
    with history_path.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(history[0].keys()))
        w.writeheader()
        w.writerows(history)

    # ---- Final evaluation: reload what was saved, so the tested weights are the shipped weights. ----
    best = torch.load(best_path, map_location="cpu", weights_only=False)
    model.load_state_dict(best["model_state_dict"])
    model.to(device)
    val_logits, val_y = predict_logits(model, val_loader, device, use_amp=False)
    val_m = compute_metrics(val_logits, val_y)
    arrays: dict[str, np.ndarray] = {"val_logits": val_logits, "val_y": val_y}
    test_m: dict[str, Any] | None = None
    external = None
    # Experiments compare on validation only. Every look at test (or at the semi-independent external set) while
    # choosing between models turns it into another validation set.
    if not args.skip_test:
        test_loader = DataLoader(CTDataset(imgs_t[idx["test"]], y_all[idx["test"]], eval_tf), batch_size=args.batch_size * 2, **loader_kw)
        test_logits, test_y = predict_logits(model, test_loader, device, use_amp=False)
        test_m = compute_metrics(test_logits, test_y)
        arrays.update(test_logits=test_logits, test_y=test_y)
        external = evaluate_external(model, df, images, eval_tf, device, args)

    np.savez_compressed(DATA_DIR / f"{args.name}_logits.npz", **arrays)

    limitation = None
    report_json = DATA_DIR / "report.json"
    if report_json.exists():
        limitation = json.loads(report_json.read_text()).get("limitation")
    meta = {
        "arch": args.arch, "n_classes": len(CLASSES), "class_to_idx": CLASS_TO_IDX,
        "idx_to_class": {str(i): c for c, i in CLASS_TO_IDX.items()}, "img_size": args.img_size,
        "classifier_dropout": args.dropout, "class_mode": "stroke3", "version": f"v5-{args.name}",
        "best_epoch": best_epoch, "val_accuracy": val_m["accuracy"], "val_f1_macro": val_m["macro_f1"],
        "test_acc": test_m["accuracy"] if test_m else None, "test_f1_macro": test_m["macro_f1"] if test_m else None,
        "train_samples": int(len(idx["train"])), "val_samples": int(len(idx["val"])), "test_samples": int(len(idx["test"])),
        "class_counts": dict(zip(CLASSES, counts.tolist())),
        "training_timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "dataset": "Kaggle ozguraslank/brain-stroke-ct-dataset (Teknofest 2021), group-aware split",
        "evaluation": {"validation": val_m, "test": test_m, "external_test_stroke_vs_normal": external},
        "limitations": [limitation] if limitation else [],
        "training_args": {k: str(v) if isinstance(v, Path) else v for k, v in vars(args).items()},
        "seconds": round(time.time() - t_start),
    }
    meta_path = MODELS_DIR / f"brain_scan_{args.name}_meta.json"
    meta_path.write_text(json.dumps(meta, indent=2))

    shown = test_m or val_m
    log("\n=== RESULT (test split, evaluated once) ===" if test_m else "\n=== RESULT (VALIDATION only: --skip-test, test and external untouched) ===")
    log(f"best epoch {best_epoch} | val macro-F1 {val_m['macro_f1']:.3f} | accuracy {shown['accuracy']:.3f} | macro-F1 {shown['macro_f1']:.3f}")
    for c in CLASSES:
        pc = shown["per_class"][c]
        log(f"  {c:<20} precision {pc['precision']:.3f}  recall {pc['recall']:.3f}  f1 {pc['f1']:.3f}  (n={pc['support']})")
    svn = shown["stroke_vs_normal"]
    log(f"  stroke vs normal: sensitivity {svn['sensitivity']:.3f}  specificity {svn['specificity']:.3f}  missed strokes {svn['missed_strokes']}")
    log(f"  confusion (rows=true, cols=pred {[c.split()[0] for c in CLASSES]}): {shown['confusion_matrix']['rows_true_cols_pred']}")
    if external:
        for k, v in external.items():
            log(f"  external[{k}] n={v['n']} sensitivity {v['sensitivity']} specificity {v['specificity']}")
    log(f"saved: {best_path.name}, {meta_path.name}, {history_path.name}")

    if args.promote:
        assert test_m is not None
        if test_m["macro_f1"] < PROMOTE_MIN_MACRO_F1:
            log(f"[promote] REFUSED: test macro-F1 {test_m['macro_f1']:.3f} < {PROMOTE_MIN_MACRO_F1}")
            sys.exit(3)
        shutil.copy2(best_path, MODELS_DIR / "brain_scan_classifier.pt")
        shutil.copy2(meta_path, MODELS_DIR / "brain_scan_classifier_meta.json")
        log("[promote] server will now load this model (restart server.py).")


if __name__ == "__main__":
    main()
