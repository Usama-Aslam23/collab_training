"""
Step 3: Train the tactical motif classifier.

Workflow (recommended for large datasets):
  1. Precompute: python precompute_tensors.py --data cleaned_puzzles.parquet --labels artifacts/final_labels.json --output-dir training_data
  2. Train:     python train.py --precomputed-dir training_data --epochs 10 --batch-size 128 --num-workers 2
     Laptop / low RAM: add --low-memory or use --batch-size 32 --num-workers 0 --device cpu

Or train directly from parquet (slower):
  python train.py --data cleaned_puzzles.parquet --labels artifacts/final_labels.json --epochs 10

Resume training (e.g. after running on a data chunk):
  python train.py --precomputed-dir training_data --resume output/last_model.pt --epochs 20
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
import time

import torch
from torch.utils.data import DataLoader
from tqdm import tqdm

# Allow running as python training/train.py from repo root
sys.path.insert(0, str(Path(__file__).resolve().parent))

from dataset import (
    compute_pos_weight,
    compute_pos_weight_from_metadata,
    load_precomputed_metadata,
    make_weighted_sampler,
    resolve_precomputed_dir,
    train_val_split,
    train_val_split_precomputed,
)
from evaluate import evaluate_with_names, format_per_label_table
from encode_board import NUM_PLANES
from model import TacticalClassifier
from utils import save_json


def resolve_training_device(requested: str | None) -> torch.device:
    """
    Pick a device that actually works. Some installs report cuda available but fail on use
    (e.g. CPU-only wheels, broken drivers); fall back to CPU instead of crashing.
    """
    if requested:
        req = requested.strip().lower()
        if req in ("cuda", "gpu"):
            if not torch.cuda.is_available():
                print("Warning: CUDA requested but torch.cuda.is_available() is False; using CPU.")
                return torch.device("cpu")
            try:
                torch.zeros(1, device="cuda")
                return torch.device("cuda")
            except Exception as e:
                print(f"Warning: CUDA not usable ({e}); using CPU.")
                return torch.device("cpu")
        return torch.device(requested)
    if torch.cuda.is_available():
        try:
            torch.zeros(1, device="cuda")
            return torch.device("cuda")
        except Exception:
            print("Warning: torch.cuda.is_available() was True but CUDA init failed; using CPU.")
            return torch.device("cpu")
    return torch.device("cpu")


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Train tactical motif classifier (parquet or precomputed shards)")
    p.add_argument("--data", type=str, default=None, help="Path to cleaned_puzzles.parquet (required if not using --precomputed-dir)")
    p.add_argument("--precomputed-dir", type=str, default=None, help="Path to precomputed shards (training_data/); use for 2-3x speedup")
    p.add_argument("--labels", type=str, default="artifacts/final_labels.json", help="Path to final_labels.json (used only for --data)")
    p.add_argument("--epochs", type=int, default=10, help="Number of epochs")
    p.add_argument("--batch-size", type=int, default=256, help="Batch size")
    p.add_argument("--lr", type=float, default=1e-3, help="Learning rate")
    p.add_argument("--output-dir", type=str, default="output", help="Where to save artifacts")
    p.add_argument("--val-ratio", type=float, default=0.2, help="Validation fraction")
    p.add_argument("--seed", type=int, default=42, help="Random seed")
    p.add_argument("--device", type=str, default=None, help="cuda, cpu, or leave empty for auto")
    p.add_argument("--use-sampler", action="store_true", help="Use WeightedRandomSampler (helps rare labels)")
    p.add_argument("--grad-clip", type=float, default=1.0, help="Gradient clipping max norm (0 to disable)")
    p.add_argument("--patience", type=int, default=3, help="Early stopping patience (epochs)")
    p.add_argument("--scheduler", type=str, default="plateau", choices=["none", "plateau"], help="LR scheduler")
    p.add_argument("--sample-limit", type=int, default=None, help="Limit number of rows (parquet path only)")
    p.add_argument("--num-workers", type=int, default=None, help="DataLoader workers (default: 2 for precomputed, 0 for parquet)")
    p.add_argument("--pin-memory", action="store_true", dest="pin_memory", default=None, help="Pin memory (default: True on CUDA)")
    p.add_argument("--no-pin-memory", action="store_false", dest="pin_memory", help="Disable pin memory")
    p.add_argument("--persistent-workers", action="store_true", dest="persistent_workers", default=None, help="Use persistent workers (default: True when num_workers>0)")
    p.add_argument("--no-persistent-workers", action="store_false", dest="persistent_workers", help="Disable persistent workers")
    p.add_argument("--resume", type=str, default=None, help="Resume from checkpoint path (e.g. output/last_model.pt)")
    p.add_argument(
        "--low-memory",
        action="store_true",
        help="Reduce RAM: cap batch size at 64, num_workers=0, pin_memory=False (laptop / long runs)",
    )
    return p.parse_args()


def main() -> None:
    total_stages = 7
    args = parse_args()
    use_precomputed = args.precomputed_dir is not None
    if not use_precomputed and args.data is None:
        raise SystemExit("Provide either --data (parquet) or --precomputed-dir")
    if use_precomputed and args.data is not None:
        print("Using --precomputed-dir; --data is ignored.")
    torch.manual_seed(args.seed)

    t_start = time.time()
    print(f"[1/{total_stages}] Starting script...")
    device = resolve_training_device(args.device)

    batch_size = args.batch_size
    if args.low_memory:
        batch_size = min(batch_size, 64)
        if batch_size < args.batch_size:
            print(f"  --low-memory: batch size {args.batch_size} -> {batch_size}")

    # DataLoader defaults: fewer workers by default to avoid RAM spikes (each worker holds data)
    num_workers = args.num_workers if args.num_workers is not None else (2 if use_precomputed else 0)
    if args.low_memory:
        num_workers = 0
    if args.pin_memory is not None:
        pin_memory = bool(args.pin_memory)
    elif args.low_memory:
        pin_memory = False
    else:
        pin_memory = device.type == "cuda"
    persistent_workers = args.persistent_workers if args.persistent_workers is not None else (num_workers > 0)
    if args.low_memory:
        persistent_workers = False
    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    print(f"  Pipeline: {'precomputed tensors' if use_precomputed else 'raw FEN (parquet)'}")
    print(f"  Device: {device}")
    print(f"  done in {time.time() - t_start:.1f}s")

    t0 = time.time()
    print(f"[2/{total_stages}] Loading dataset...")
    if use_precomputed:
        precomputed_path = resolve_precomputed_dir(args.precomputed_dir)
        metadata = load_precomputed_metadata(precomputed_path)
        splits = train_val_split_precomputed(precomputed_path, val_ratio=args.val_ratio, seed=args.seed)
        train_ds, val_ds = splits.train, splits.val
        label_list = splits.label_list
        vocab = splits.vocab
        num_labels = len(label_list)
        pos_weight = compute_pos_weight_from_metadata(metadata)
        pos_weight = pos_weight.to(device)
    else:
        splits = train_val_split(
            Path(args.data),
            Path(args.labels),
            val_ratio=args.val_ratio,
            seed=args.seed,
            sample_limit=args.sample_limit,
        )
        train_ds, val_ds = splits.train, splits.val
        label_list = splits.label_list
        vocab = splits.vocab
        num_labels = len(label_list)
        pos_weight = compute_pos_weight(train_ds)
        pos_weight = pos_weight.to(device)
    print(f"  Train rows: {len(train_ds):,}")
    print(f"  Validation rows: {len(val_ds):,}")
    print(f"  Number of labels: {num_labels}")
    print("  Labels:")
    for lbl in label_list:
        print(f"    {lbl}")
    print(f"  done in {time.time() - t0:.1f}s")

    t0 = time.time()
    print(f"[3/{total_stages}] Creating DataLoaders (num_workers={num_workers}, pin_memory={pin_memory})...")
    sampler = make_weighted_sampler(train_ds) if args.use_sampler else None
    train_loader = DataLoader(
        train_ds,
        batch_size=batch_size,
        shuffle=(sampler is None),
        sampler=sampler,
        num_workers=num_workers,
        pin_memory=pin_memory,
        persistent_workers=persistent_workers if num_workers > 0 else False,
    )
    val_loader = DataLoader(
        val_ds,
        batch_size=batch_size,
        shuffle=False,
        num_workers=num_workers,
        pin_memory=pin_memory,
        persistent_workers=persistent_workers if num_workers > 0 else False,
    )
    print(f"  done in {time.time() - t0:.1f}s")

    t0 = time.time()
    print(f"[4/{total_stages}] Class weights ready.")
    criterion = torch.nn.BCEWithLogitsLoss(pos_weight=pos_weight)
    print(f"  done in {time.time() - t0:.1f}s")

    t0 = time.time()
    print(f"[5/{total_stages}] Creating model...")
    model = TacticalClassifier(num_labels=num_labels)
    start_epoch = 1
    best_f1 = -1.0
    epochs_no_improve = 0
    metrics_history: list[dict] = []

    # Resume from checkpoint if requested
    resume_path = None
    loaded_ckpt = None
    if args.resume is not None:
        rp = Path(args.resume)
        resume_path = rp if rp.is_absolute() else output_dir / rp
    if resume_path is not None and resume_path.exists():
        loaded_ckpt = torch.load(resume_path, map_location="cpu", weights_only=False)
        model.load_state_dict(loaded_ckpt["model_state_dict"])
        start_epoch = loaded_ckpt.get("epoch", 0) + 1
        best_f1 = loaded_ckpt.get("best_f1", -1.0)
        if "metrics_history" in loaded_ckpt:
            metrics_history = loaded_ckpt["metrics_history"]
        print(f"  Resumed from {resume_path} (starting epoch {start_epoch}, best_f1={best_f1:.4f})")

    model = model.to(device)
    optimizer = torch.optim.Adam(model.parameters(), lr=args.lr)
    if loaded_ckpt is not None and loaded_ckpt.get("optimizer_state_dict") is not None:
        try:
            optimizer.load_state_dict(loaded_ckpt["optimizer_state_dict"])
            print("  Restored optimizer state.")
        except Exception:
            pass
    scheduler = None
    if args.scheduler == "plateau":
        scheduler = torch.optim.lr_scheduler.ReduceLROnPlateau(optimizer, mode="max", patience=1, factor=0.5)

    t0 = time.time()
    print(f"[6/{total_stages}] Moving model to device...")
    print(f"  Device: {device}")
    print(f"  done in {time.time() - t0:.1f}s")

    print(f"[7/{total_stages}] Starting epoch loop...")
    for epoch in range(start_epoch, args.epochs + 1):
        t0 = time.time()
        model.train()
        total_loss = 0.0

        for x, y in tqdm(train_loader, desc=f"Epoch {epoch}/{args.epochs}"):
            x = x.to(device)
            y = y.to(device)
            optimizer.zero_grad(set_to_none=True)
            logits = model(x)
            loss = criterion(logits, y)
            loss.backward()
            if args.grad_clip and args.grad_clip > 0:
                torch.nn.utils.clip_grad_norm_(model.parameters(), args.grad_clip)
            optimizer.step()
            total_loss += loss.item()

        train_loss = total_loss / max(len(train_loader), 1)

        # Validation
        model.eval()
        val_loss = 0.0
        all_logits: list[torch.Tensor] = []
        all_targets: list[torch.Tensor] = []
        with torch.no_grad():
            for x, y in val_loader:
                x = x.to(device)
                y = y.to(device)
                logits = model(x)
                loss = criterion(logits, y)
                val_loss += loss.item()
                all_logits.append(logits.cpu())
                all_targets.append(y.cpu())
        val_loss /= max(len(val_loader), 1)

        logits_cpu = torch.cat(all_logits, dim=0)
        targets_cpu = torch.cat(all_targets, dim=0)
        del all_logits, all_targets
        metrics = evaluate_with_names(logits_cpu, targets_cpu, label_list, threshold=0.5)
        metrics.update({"epoch": epoch, "train_loss": float(train_loss), "val_loss": float(val_loss)})
        metrics_history.append(metrics)
        del logits_cpu, targets_cpu

        micro_f1 = float(metrics["micro_f1"])
        macro_f1 = float(metrics["macro_f1"])
        elapsed = time.time() - t0
        print(f"Epoch {epoch}  train_loss={train_loss:.4f}  val_loss={val_loss:.4f}  micro_f1={micro_f1:.4f}  macro_f1={macro_f1:.4f}  ({elapsed:.1f}s)")

        if scheduler is not None:
            scheduler.step(micro_f1)

        # Save last each epoch (for resume)
        torch.save(
            {
                "model_state_dict": model.state_dict(),
                "optimizer_state_dict": optimizer.state_dict(),
                "epoch": epoch,
                "best_f1": best_f1,
                "metrics_history": metrics_history,
                "label_list": label_list,
                "vocab": vocab,
                "num_planes": NUM_PLANES,
            },
            output_dir / "last_model.pt",
        )

        # Early stopping + best checkpoint
        if micro_f1 > best_f1:
            best_f1 = micro_f1
            epochs_no_improve = 0
            torch.save(
                {
                    "model_state_dict": model.state_dict(),
                    "optimizer_state_dict": optimizer.state_dict(),
                    "epoch": epoch,
                    "best_f1": best_f1,
                    "metrics_history": metrics_history,
                    "label_list": label_list,
                    "vocab": vocab,
                    "num_planes": NUM_PLANES,
                },
                output_dir / "best_model.pt",
            )
        else:
            epochs_no_improve += 1
            if epochs_no_improve >= args.patience:
                print(f"Early stopping (no micro_f1 improvement for {args.patience} epochs). Best micro_f1={best_f1:.4f}")
                break

    save_json(output_dir / "metrics.json", {"epochs": metrics_history})
    save_json(output_dir / "final_labels.json", label_list)
    print(f"Saved artifacts to {output_dir}")

    # Pretty per-label report from last epoch
    if metrics_history:
        print(format_per_label_table(metrics_history[-1]["per_label"]))


if __name__ == "__main__":
    main()
