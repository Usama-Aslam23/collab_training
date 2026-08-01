"""
Train tactical motif classifier (parquet or precomputed shards).
In Colab: run from colab_training/ or ensure this dir is on sys.path.
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

import torch
from torch.utils.data import DataLoader
from tqdm import tqdm

sys.path.insert(0, str(Path(__file__).resolve().parent))
from dataset import (
    compute_pos_weight,
    compute_pos_weight_from_metadata,
    load_precomputed_metadata,
    make_weighted_sampler,
    train_val_split,
    train_val_split_precomputed,
)
from evaluate import evaluate_with_names, format_per_label_table
from encode_board import NUM_PLANES
from model import TacticalClassifier
from utils import save_json


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Train tactical motif classifier")
    p.add_argument("--data", type=str, default=None, help="Path to cleaned_puzzles.parquet")
    p.add_argument("--precomputed-dir", type=str, default=None, help="Path to precomputed shards")
    p.add_argument("--labels", type=str, default="final_labels.json", help="Path to final_labels.json (for --data)")
    p.add_argument("--epochs", type=int, default=10)
    p.add_argument("--batch-size", type=int, default=256)
    p.add_argument("--lr", type=float, default=1e-3)
    p.add_argument("--output-dir", type=str, default="output")
    p.add_argument("--val-ratio", type=float, default=0.2)
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--device", type=str, default=None)
    p.add_argument("--use-sampler", action="store_true")
    p.add_argument("--grad-clip", type=float, default=1.0)
    p.add_argument("--patience", type=int, default=3)
    p.add_argument("--scheduler", type=str, default="plateau", choices=["none", "plateau"])
    p.add_argument("--sample-limit", type=int, default=None)
    p.add_argument("--num-workers", type=int, default=0)
    p.add_argument("--pin-memory", action="store_true", dest="pin_memory", default=None)
    p.add_argument("--no-pin-memory", action="store_false", dest="pin_memory")
    p.add_argument("--persistent-workers", action="store_true", dest="persistent_workers", default=None)
    p.add_argument("--no-persistent-workers", action="store_false", dest="persistent_workers")
    p.add_argument("--resume", type=str, default=None)
    return p.parse_args()


def main() -> None:
    total_stages = 7
    args = parse_args()
    use_precomputed = args.precomputed_dir is not None
    if not use_precomputed and args.data is None:
        raise SystemExit("Provide --data or --precomputed-dir")
    if use_precomputed and args.data:
        print("Using --precomputed-dir; --data ignored.")
    torch.manual_seed(args.seed)

    # Colab RAM safety: for precomputed shards, too many workers can OOM because each worker loads shards.
    # Start with 0-2 workers; increase if you have plenty of RAM.
    num_workers = args.num_workers
    # Colab stability: default pin_memory=False unless explicitly enabled
    pin_memory = bool(args.pin_memory) if args.pin_memory is not None else False
    persistent_workers = args.persistent_workers if args.persistent_workers is not None else (num_workers > 0)

    t_start = time.time()
    print(f"[1/{total_stages}] Starting...")
    device = torch.device(args.device or ("cuda" if torch.cuda.is_available() else "cpu"))
    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    print(f"  Pipeline: {'precomputed' if use_precomputed else 'parquet'}  Device: {device}")
    print(f"  done in {time.time() - t_start:.1f}s")

    t0 = time.time()
    print(f"[2/{total_stages}] Loading dataset...")
    if use_precomputed:
        precomputed_path = Path(args.precomputed_dir)
        metadata = load_precomputed_metadata(precomputed_path)
        splits = train_val_split_precomputed(precomputed_path, val_ratio=args.val_ratio, seed=args.seed)
        pos_weight = compute_pos_weight_from_metadata(metadata).to(device)
    else:
        splits = train_val_split(Path(args.data), Path(args.labels), val_ratio=args.val_ratio, seed=args.seed, sample_limit=args.sample_limit)
        pos_weight = compute_pos_weight(splits.train).to(device)
    train_ds, val_ds = splits.train, splits.val
    label_list = splits.label_list
    vocab = splits.vocab
    num_labels = len(label_list)
    print(f"  Train: {len(train_ds):,}  Val: {len(val_ds):,}  Labels: {num_labels}")
    print(f"  done in {time.time() - t0:.1f}s")

    t0 = time.time()
    print(f"[3/{total_stages}] DataLoaders (num_workers={num_workers})...")
    if use_precomputed and args.use_sampler:
        raise ValueError(
            "--use-sampler is disabled for --precomputed-dir runs on large datasets. "
            "Computing make_weighted_sampler() requires scanning all samples and is too expensive. "
            "Use pos_weight (already enabled) and consider smaller subsets for sampling experiments."
        )
    sampler = make_weighted_sampler(train_ds) if (args.use_sampler and not use_precomputed) else None
    train_loader = DataLoader(train_ds, batch_size=args.batch_size, shuffle=(sampler is None), sampler=sampler, num_workers=num_workers, pin_memory=pin_memory, persistent_workers=persistent_workers if num_workers > 0 else False)
    val_loader = DataLoader(val_ds, batch_size=args.batch_size, shuffle=False, num_workers=num_workers, pin_memory=pin_memory, persistent_workers=persistent_workers if num_workers > 0 else False)
    print(f"  done in {time.time() - t0:.1f}s")

    print(f"[4/{total_stages}] Class weights ready.")
    criterion = torch.nn.BCEWithLogitsLoss(pos_weight=pos_weight)

    print(f"[5/{total_stages}] Creating model...")
    model = TacticalClassifier(num_labels=num_labels)
    start_epoch = 1
    best_f1 = -1.0
    epochs_no_improve = 0
    metrics_history: list[dict] = []
    resume_path = None
    if args.resume:
        rp = Path(args.resume)
        resume_path = rp if rp.is_absolute() else output_dir / rp
    loaded_ckpt = None
    if resume_path is not None and resume_path.exists():
        loaded_ckpt = torch.load(resume_path, map_location=device, weights_only=False)
        model.load_state_dict(loaded_ckpt["model_state_dict"])
        start_epoch = loaded_ckpt.get("epoch", 0) + 1
        best_f1 = loaded_ckpt.get("best_f1", -1.0)
        if "metrics_history" in loaded_ckpt:
            metrics_history = loaded_ckpt["metrics_history"]
        print(f"  Resumed from {resume_path} (epoch {start_epoch}, best_f1={best_f1:.4f})")

    model = model.to(device)
    optimizer = torch.optim.Adam(model.parameters(), lr=args.lr)
    if loaded_ckpt and loaded_ckpt.get("optimizer_state_dict"):
        try:
            optimizer.load_state_dict(loaded_ckpt["optimizer_state_dict"])
            print("  Optimizer state restored.")
        except Exception:
            pass
    scheduler = torch.optim.lr_scheduler.ReduceLROnPlateau(optimizer, mode="max", patience=1, factor=0.5) if args.scheduler == "plateau" else None

    print(f"[6/{total_stages}] Model on {device}.")
    print(f"[7/{total_stages}] Training...")
    for epoch in range(start_epoch, args.epochs + 1):
        t0 = time.time()
        model.train()
        total_loss = 0.0
        for x, y in tqdm(train_loader, desc=f"Epoch {epoch}/{args.epochs}"):
            x, y = x.to(device), y.to(device)
            optimizer.zero_grad(set_to_none=True)
            loss = criterion(model(x), y)
            loss.backward()
            if args.grad_clip > 0:
                torch.nn.utils.clip_grad_norm_(model.parameters(), args.grad_clip)
            optimizer.step()
            total_loss += loss.item()
        train_loss = total_loss / max(len(train_loader), 1)

        model.eval()
        val_loss = 0.0
        all_logits, all_targets = [], []
        with torch.no_grad():
            for x, y in val_loader:
                x, y = x.to(device), y.to(device)
                logits = model(x)
                val_loss += criterion(logits, y).item()
                all_logits.append(logits.cpu())
                all_targets.append(y.cpu())
        val_loss /= max(len(val_loader), 1)
        logits_cpu = torch.cat(all_logits, dim=0)
        targets_cpu = torch.cat(all_targets, dim=0)
        metrics = evaluate_with_names(logits_cpu, targets_cpu, label_list, threshold=0.5)
        metrics.update({"epoch": epoch, "train_loss": float(train_loss), "val_loss": float(val_loss)})
        metrics_history.append(metrics)
        micro_f1 = float(metrics["micro_f1"])
        macro_f1 = float(metrics["macro_f1"])
        elapsed = time.time() - t0
        print(f"Epoch {epoch}  loss={train_loss:.4f}  val_loss={val_loss:.4f}  micro_f1={micro_f1:.4f}  macro_f1={macro_f1:.4f}  ({elapsed:.1f}s)")

        if scheduler:
            scheduler.step(micro_f1)

        ckpt = {"model_state_dict": model.state_dict(), "optimizer_state_dict": optimizer.state_dict(), "epoch": epoch, "best_f1": best_f1, "metrics_history": metrics_history, "label_list": label_list, "vocab": vocab, "num_planes": NUM_PLANES}
        torch.save(ckpt, output_dir / "last_model.pt")
        if micro_f1 > best_f1:
            best_f1 = micro_f1
            epochs_no_improve = 0
            torch.save(ckpt, output_dir / "best_model.pt")
        else:
            epochs_no_improve += 1
            if epochs_no_improve >= args.patience:
                print(f"Early stopping. Best micro_f1={best_f1:.4f}")
                break

    save_json(output_dir / "metrics.json", {"epochs": metrics_history})
    save_json(output_dir / "final_labels.json", label_list)
    print(f"Saved to {output_dir}")
    if metrics_history:
        print(format_per_label_table(metrics_history[-1]["per_label"]))


if __name__ == "__main__":
    main()
