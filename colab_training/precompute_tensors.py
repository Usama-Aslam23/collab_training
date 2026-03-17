"""
Precompute board tensors and multi-hot labels from cleaned parquet.
Run once, then train with --precomputed-dir for 2-3x speedup.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import pandas as pd
import torch
from tqdm import tqdm

sys.path.insert(0, str(Path(__file__).resolve().parent))
from encode_board import NUM_PLANES, fen_to_tensor
from labels import build_label_vocab_from_list, load_final_labels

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
            X_list.append(fen_to_tensor(row["FEN"]))
            y_list.append(labels_to_multihot(row["labels"], vocab, num_labels))
        X = torch.stack(X_list, dim=0)
        y = torch.stack(y_list, dim=0)
        label_sums += y.sum(dim=0).double()
        torch.save({"X": X, "y": y}, out_dir / f"shard_{shard_id:03d}.pt")
        shard_samples.append(n)
        print(f"  Saved shard_{shard_id:03d}.pt  X {X.shape}  y {y.shape}")
        shard_id += 1
        start = end

    num_shards = len(shard_samples)
    num_samples = sum(shard_samples)
    metadata = {
        "num_shards": num_shards,
        "num_samples": num_samples,
        "num_labels": num_labels,
        "label_vocab": label_list,
        "tensor_shape": [NUM_PLANES, 8, 8],
        "shard_samples": shard_samples,
        "label_sums": label_sums.numpy().tolist(),
    }
    with open(out_dir / "metadata.json", "w") as f:
        json.dump(metadata, f, indent=2)
    print(f"Saved metadata.json  Total: {num_samples:,}  Shards: {num_shards}  Labels: {num_labels}")


if __name__ == "__main__":
    main()
