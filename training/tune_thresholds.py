"""
Tune per-label thresholds for a multi-label tactical motif classifier.

Usage:
  python tune_thresholds.py --model output/best_model.pt --data cleaned_puzzles.parquet --labels output/final_labels.json

If the checkpoint contains label_list/vocab, those are used automatically.
Otherwise, --labels is required.

This script:
  - runs inference on the validation split to collect logits/targets
  - grid-searches thresholds per label in [0.05, 0.95] step 0.01 maximizing per-label F1
  - saves output/thresholds.json (or --output)
  - prints metrics comparison vs fixed threshold=0.5
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import torch
from sklearn.metrics import f1_score, precision_score, recall_score
from torch.utils.data import DataLoader
from tqdm import tqdm

from dataset import train_val_split, train_val_split_precomputed
from evaluate import format_per_label_table
from model import TacticalClassifier


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Tune per-label thresholds on validation set")
    p.add_argument("--model", required=True, type=str, help="Path to checkpoint (.pt)")
    p.add_argument("--data", type=str, default=None, help="Path to cleaned_puzzles.parquet (required unless --precomputed-dir)")
    p.add_argument("--precomputed-dir", type=str, default=None, help="Path to precomputed shards directory (optional)")
    p.add_argument("--labels", type=str, default=None, help="Path to final_labels.json (required for --data if ckpt lacks labels)")
    p.add_argument("--val-ratio", type=float, default=0.2, help="Validation fraction (must match training)")
    p.add_argument("--seed", type=int, default=42, help="Seed for split (must match training)")
    p.add_argument("--batch-size", type=int, default=512, help="Batch size for inference")
    p.add_argument("--num-workers", type=int, default=0, help="DataLoader workers for inference")
    p.add_argument("--device", type=str, default=None, help="cuda or cpu (default: auto)")
    p.add_argument("--output", type=str, default="output/thresholds.json", help="Where to save thresholds.json")
    return p.parse_args()


def _metrics_from_preds(
    targets: np.ndarray,  # (N, L) {0,1}
    preds: np.ndarray,  # (N, L) {0,1}
    label_names: list[str],
) -> dict:
    micro_p = precision_score(targets, preds, average="micro", zero_division=0)
    micro_r = recall_score(targets, preds, average="micro", zero_division=0)
    micro_f1 = f1_score(targets, preds, average="micro", zero_division=0)
    macro_p = precision_score(targets, preds, average="macro", zero_division=0)
    macro_r = recall_score(targets, preds, average="macro", zero_division=0)
    macro_f1 = f1_score(targets, preds, average="macro", zero_division=0)

    per_p = precision_score(targets, preds, average=None, zero_division=0)
    per_r = recall_score(targets, preds, average=None, zero_division=0)
    per_f1 = f1_score(targets, preds, average=None, zero_division=0)
    per_label = []
    for i, name in enumerate(label_names):
        per_label.append(
            {"label": name, "precision": float(per_p[i]), "recall": float(per_r[i]), "f1": float(per_f1[i])}
        )

    return {
        "micro_precision": float(micro_p),
        "micro_recall": float(micro_r),
        "micro_f1": float(micro_f1),
        "macro_precision": float(macro_p),
        "macro_recall": float(macro_r),
        "macro_f1": float(macro_f1),
        "per_label": per_label,
    }


def main() -> None:
    args = parse_args()
    device = torch.device(args.device or ("cuda" if torch.cuda.is_available() else "cpu"))

    ckpt_path = Path(args.model)
    ckpt = torch.load(ckpt_path, map_location="cpu", weights_only=False)

    label_list = ckpt.get("label_list")
    if label_list is None:
        if args.labels is None:
            raise SystemExit("Checkpoint missing label_list; pass --labels path to final_labels.json")
        with open(args.labels, "r") as f:
            label_list = json.load(f)
    if not isinstance(label_list, list) or not all(isinstance(x, str) for x in label_list):
        raise SystemExit("Invalid label_list; expected list[str]")
    num_labels = len(label_list)

    # Build validation dataset (must match training split settings)
    if args.precomputed_dir is not None:
        splits = train_val_split_precomputed(Path(args.precomputed_dir), val_ratio=args.val_ratio, seed=args.seed)
    else:
        if args.data is None:
            raise SystemExit("Provide --data cleaned_puzzles.parquet or --precomputed-dir")
        if args.labels is None and ckpt.get("label_list") is None:
            raise SystemExit("For --data, pass --labels final_labels.json unless checkpoint includes label_list")
        labels_path = Path(args.labels) if args.labels is not None else Path("output/final_labels.json")
        splits = train_val_split(Path(args.data), labels_path, val_ratio=args.val_ratio, seed=args.seed, sample_limit=None)

    val_ds = splits.val

    # Load model
    model = TacticalClassifier(num_labels=num_labels)
    model.load_state_dict(ckpt["model_state_dict"])
    model.to(device)
    model.eval()

    loader = DataLoader(
        val_ds,
        batch_size=args.batch_size,
        shuffle=False,
        num_workers=args.num_workers,
        pin_memory=(device.type == "cuda"),
        persistent_workers=(args.num_workers > 0),
    )

    # Collect logits/targets
    all_logits: list[torch.Tensor] = []
    all_targets: list[torch.Tensor] = []
    with torch.no_grad():
        for x, y in tqdm(loader, desc="Inference (val)"):
            x = x.to(device)
            logits = model(x).cpu()
            all_logits.append(logits)
            all_targets.append(y.cpu())
    logits = torch.cat(all_logits, dim=0)
    targets = torch.cat(all_targets, dim=0)

    probs = torch.sigmoid(logits).numpy()
    targets_np = targets.numpy().astype(np.int32)

    # Baseline at threshold=0.5
    base_preds = (probs >= 0.5).astype(np.int32)
    base_metrics = _metrics_from_preds(targets_np, base_preds, label_list)

    # Tune thresholds per label
    thresholds = np.zeros(num_labels, dtype=np.float32)
    grid = np.round(np.arange(0.05, 0.951, 0.01), 2)
    for j in range(num_labels):
        y_true = targets_np[:, j]
        p = probs[:, j]
        best_thr = 0.5
        best_f1 = -1.0
        for thr in grid:
            y_pred = (p >= thr).astype(np.int32)
            f1 = f1_score(y_true, y_pred, zero_division=0)
            if f1 > best_f1:
                best_f1 = f1
                best_thr = float(thr)
        thresholds[j] = best_thr

    tuned_preds = (probs >= thresholds[None, :]).astype(np.int32)
    tuned_metrics = _metrics_from_preds(targets_np, tuned_preds, label_list)

    # Save thresholds
    out_path = Path(args.output)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    thresholds_dict = {label_list[i]: float(thresholds[i]) for i in range(num_labels)}
    with open(out_path, "w") as f:
        json.dump(thresholds_dict, f, indent=2)

    # Report
    print(f"Saved thresholds to {out_path}")
    print()
    print("Metric        | Threshold=0.5 | Tuned")
    print("-------------------------------------")
    print(f"micro_f1      | {base_metrics['micro_f1']:.4f}        | {tuned_metrics['micro_f1']:.4f}")
    print(f"macro_f1      | {base_metrics['macro_f1']:.4f}        | {tuned_metrics['macro_f1']:.4f}")
    print()
    print("Per-label metrics (tuned):")
    print(format_per_label_table(tuned_metrics["per_label"]))


if __name__ == "__main__":
    main()

