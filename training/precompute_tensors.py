"""
Precompute board tensors and multi-hot labels from cleaned parquet.

Run once to build sharded .pt files; then train with --precomputed-dir for 2-3x speedup.

Workflow:
  Step 1: python precompute_tensors.py --data cleaned_puzzles.parquet --labels artifacts/final_labels.json --output-dir training_data
  Step 2: python train.py --precomputed-dir training_data --epochs 10 --batch-size 256 --num-workers 4

Output:
  training_data/
    shard_000.pt   # X [N, C, 8, 8], y [N, L]
    shard_001.pt
    ...
    metadata.json  # num_shards, num_samples, num_labels, label_vocab, tensor_shape, shard_samples
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import pandas as pd
import torch
from tqdm import tqdm

from encode_board import NUM_PLANES, fen_to_tensor
from labels import build_label_vocab_from_list, load_final_labels

# Default chunk size: ~50k rows per shard keeps memory and file size reasonable
DEFAULT_CHUNK_SIZE = 50_000


def labels_to_multihot(label_list: list, vocab: dict[str, int], num_labels: int) -> torch.Tensor:
    y = torch.zeros(num_labels, dtype=torch.float32)
    for lbl in label_list:
        idx = vocab.get(lbl)
        if idx is not None:
            y[idx] = 1.0
    return y


def main() -> None:
    p = argparse.ArgumentParser(description="Precompute board tensors and labels into shards")
    p.add_argument("--data", required=True, type=str, help="Path to cleaned_puzzles.parquet")
    p.add_argument("--labels", required=True, type=str, help="Path to final_labels.json")
    p.add_argument("--output-dir", required=True, type=str, help="Output directory (e.g. training_data)")
    p.add_argument("--chunk-size", type=int, default=DEFAULT_CHUNK_SIZE, help="Samples per shard")
    p.add_argument("--sample-limit", type=int, default=None, help="Max rows to process (for testing)")
    args = p.parse_args()

    out_dir = Path(args.output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    label_list = load_final_labels(Path(args.labels))
    vocab = build_label_vocab_from_list(label_list)
    num_labels = len(label_list)

    df = pd.read_parquet(args.data)
    if "FEN" not in df.columns or "labels" not in df.columns:
        raise ValueError("Parquet must have columns: FEN, labels")

    total = len(df)
    if args.sample_limit is not None and total > args.sample_limit:
        df = df.sample(n=args.sample_limit, random_state=42).reset_index(drop=True)
        total = len(df)
    print(f"Processing {total:,} rows in chunks of {args.chunk_size:,}")

    shard_samples: list[int] = []
    label_sums = torch.zeros(num_labels, dtype=torch.float64)
    shard_id = 0
    start = 0

    while start < total:
        end = min(start + args.chunk_size, total)
        chunk = df.iloc[start:end]
        n = len(chunk)

        X_list: list[torch.Tensor] = []
        y_list: list[torch.Tensor] = []

        for i in tqdm(range(n), desc=f"Shard {shard_id}", leave=False):
            row = chunk.iloc[i]
            x = fen_to_tensor(row["FEN"])
            y = labels_to_multihot(row["labels"], vocab, num_labels)
            X_list.append(x)
            y_list.append(y)

        X = torch.stack(X_list, dim=0)
        y = torch.stack(y_list, dim=0)

        label_sums += y.sum(dim=0).double()
        shard_path = out_dir / f"shard_{shard_id:03d}.pt"
        torch.save({"X": X, "y": y}, shard_path)
        shard_samples.append(n)
        print(f"  Saved {shard_path.name}  X {X.shape}  y {y.shape}")

        shard_id += 1
        start = end

    num_shards = len(shard_samples)
    num_samples = sum(shard_samples)
    # For pos_weight: (neg/pos) per label; stored for optional use in training
    label_sums_np = label_sums.numpy()
    metadata = {
        "num_shards": num_shards,
        "num_samples": num_samples,
        "num_labels": num_labels,
        "label_vocab": label_list,
        "tensor_shape": [NUM_PLANES, 8, 8],
        "shard_samples": shard_samples,
        "label_sums": label_sums_np.tolist(),
    }
    meta_path = out_dir / "metadata.json"
    with open(meta_path, "w") as f:
        json.dump(metadata, f, indent=2)
    print(f"Saved {meta_path}")
    print(f"Total samples: {num_samples:,}  Shards: {num_shards}  Labels: {num_labels}")


if __name__ == "__main__":
    main()
