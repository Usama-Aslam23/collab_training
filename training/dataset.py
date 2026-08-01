"""Dataset utilities for cleaned parquet and precomputed shards."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

import numpy as np
import pandas as pd
import torch
from torch.utils.data import Dataset, Subset, WeightedRandomSampler

from encode_board import fen_to_tensor, NUM_PLANES
from labels import build_label_vocab_from_list, load_final_labels


def labels_to_multihot(label_list: list[str], vocab: dict[str, int]) -> torch.Tensor:
    y = torch.zeros(len(vocab), dtype=torch.float32)
    for lbl in label_list:
        idx = vocab.get(lbl)
        if idx is not None:
            y[idx] = 1.0
    return y


class CleanedPuzzleDataset(Dataset):
    """
    Loads `cleaned_puzzles.parquet` with columns:
      - FEN (str)
      - labels (list[str])
      - Rating (optional)
    """

    def __init__(self, parquet_path: Path, final_labels_json: Path):
        self.parquet_path = Path(parquet_path)
        self.label_list = load_final_labels(Path(final_labels_json))
        self.vocab = build_label_vocab_from_list(self.label_list)
        self.df = pd.read_parquet(self.parquet_path)

        if "FEN" not in self.df.columns or "labels" not in self.df.columns:
            raise ValueError("Parquet must contain columns: FEN, labels")

    def __len__(self) -> int:
        return len(self.df)

    def __getitem__(self, idx: int) -> tuple[torch.Tensor, torch.Tensor]:
        row = self.df.iloc[idx]
        x = fen_to_tensor(row["FEN"])
        y = labels_to_multihot(row["labels"], self.vocab)
        return x, y


@dataclass
class SplitDatasets:
    train: CleanedPuzzleDataset
    val: CleanedPuzzleDataset
    label_list: list[str]
    vocab: dict[str, int]


def train_val_split(
    parquet_path: Path,
    final_labels_json: Path,
    val_ratio: float = 0.2,
    seed: int = 42,
    sample_limit: Optional[int] = None,
) -> SplitDatasets:
    full = CleanedPuzzleDataset(parquet_path, final_labels_json)
    loaded_rows = len(full.df)
    print(f"Loaded dataset rows: {loaded_rows:,}")

    if sample_limit is not None:
        if sample_limit >= loaded_rows:
            print("Sample limit larger than dataset size, using full dataset")
        else:
            full.df = full.df.sample(n=sample_limit, random_state=seed).reset_index(drop=True)
            print(f"Using sampled subset: {len(full.df):,} rows")

    df = full.df.sample(frac=1.0, random_state=seed).reset_index(drop=True)
    n_val = int(len(df) * val_ratio)
    df_val = df.iloc[:n_val].reset_index(drop=True)
    df_train = df.iloc[n_val:].reset_index(drop=True)

    train_ds = CleanedPuzzleDataset(parquet_path, final_labels_json)
    val_ds = CleanedPuzzleDataset(parquet_path, final_labels_json)
    train_ds.df = df_train
    val_ds.df = df_val

    return SplitDatasets(train=train_ds, val=val_ds, label_list=full.label_list, vocab=full.vocab)


# ---------------------------------------------------------------------------
# Precomputed shard dataset (lazy load; for 2-3x training speedup)
# ---------------------------------------------------------------------------


def resolve_precomputed_dir(precomputed_dir: str | Path) -> Path:
    """
    Resolve a precomputed output folder that contains metadata.json.

    If the path is relative and missing from the current working directory, also tries
    next to this package (e.g. repo root `training_data` vs `training/training_data`).
    """
    p = Path(precomputed_dir).expanduser()
    meta = "metadata.json"
    candidates: list[Path] = []
    if p.is_absolute():
        candidates.append(p)
    else:
        candidates.append(Path.cwd() / p)
        candidates.append(Path(__file__).resolve().parent / p)
    for c in candidates:
        if (c / meta).is_file():
            resolved = c.resolve()
            if len(candidates) > 1 and c == candidates[1] and not (candidates[0] / meta).is_file():
                print(f"  Resolved --precomputed-dir to {resolved} (under training/)")
            return resolved
    return (candidates[0] if not p.is_absolute() else p).resolve()


def load_precomputed_metadata(precomputed_dir: Path) -> dict:
    """Load metadata.json from a precomputed output directory."""
    path = Path(precomputed_dir) / "metadata.json"
    if not path.is_file():
        raise FileNotFoundError(
            f"{path} not found.\n"
            "  • Point --precomputed-dir at the folder that contains metadata.json and shard_*.pt.\n"
            "  • From repo root, if data lives under training/: use --precomputed-dir training/training_data\n"
            "  • Or generate it: python training/precompute_tensors.py --data <parquet> "
            "--labels artifacts/final_labels.json --output-dir training_data"
        ) from None
    with open(path, "r") as f:
        return json.load(f)


def _global_index_to_shard_local(cumulative: list[int], idx: int) -> tuple[int, int]:
    """Map global sample index to (shard_id, local_index_within_shard)."""
    for shard_id in range(len(cumulative) - 1):
        if cumulative[shard_id] <= idx < cumulative[shard_id + 1]:
            return shard_id, idx - cumulative[shard_id]
    return len(cumulative) - 2, idx - cumulative[-2]


class PrecomputedShardDataset(Dataset):
    """
    Dataset over precomputed .pt shards. Loads shards lazily (one at a time, cached)
    so memory stays bounded for millions of samples.
    """

    def __init__(self, precomputed_dir: Path, shard_ids: Optional[list[int]] = None):
        self.dir = Path(precomputed_dir)
        self.meta = load_precomputed_metadata(self.dir)
        self.num_samples = self.meta["num_samples"]
        self.label_list = self.meta["label_vocab"]
        self.vocab = {lbl: i for i, lbl in enumerate(self.label_list)}
        shard_samples_all: list[int] = self.meta["shard_samples"]
        self.num_shards = len(shard_samples_all)
        if shard_ids is None:
            self.shard_ids = list(range(self.num_shards))
        else:
            self.shard_ids = list(shard_ids)
        self.shard_samples = [shard_samples_all[i] for i in self.shard_ids]
        self.cumulative = [0]
        for n in self.shard_samples:
            self.cumulative.append(self.cumulative[-1] + int(n))
        self.num_samples = self.cumulative[-1]
        self._cache: dict[int, dict] = {}  # shard_id -> {"X": Tensor, "y": Tensor}
        self._cache_max_size = 8  # keep last few loaded shards for locality

    def __len__(self) -> int:
        return self.num_samples

    def _load_shard(self, shard_id: int) -> tuple[torch.Tensor, torch.Tensor]:
        if shard_id in self._cache:
            d = self._cache[shard_id]
            return d["X"], d["y"]
        path = self.dir / f"shard_{shard_id:03d}.pt"
        d = torch.load(path, map_location="cpu", weights_only=True)
        X, y = d["X"], d["y"]
        if len(self._cache) >= self._cache_max_size:
            # drop oldest cached shard (arbitrary)
            key = next(iter(self._cache))
            del self._cache[key]
        self._cache[shard_id] = {"X": X, "y": y}
        return X, y

    def __getitem__(self, idx: int) -> tuple[torch.Tensor, torch.Tensor]:
        shard_pos, local_idx = _global_index_to_shard_local(self.cumulative, idx)
        shard_id = self.shard_ids[shard_pos]
        X, y = self._load_shard(shard_id)
        return X[local_idx], y[local_idx]


def train_val_split_precomputed(
    precomputed_dir: Path,
    val_ratio: float = 0.2,
    seed: int = 42,
) -> SplitDatasets:
    """
    Build train/val datasets by shard boundaries to preserve locality:
      - first (1 - val_ratio) shards -> train
      - last val_ratio shards -> val
    """
    meta = load_precomputed_metadata(Path(precomputed_dir))
    shard_samples_all: list[int] = meta["shard_samples"]
    num_shards = len(shard_samples_all)
    n_val_shards = max(1, int(num_shards * val_ratio))
    n_train_shards = num_shards - n_val_shards

    train_shard_ids = list(range(0, n_train_shards))
    val_shard_ids = list(range(n_train_shards, num_shards))

    print(f"Precomputed shards: {num_shards}")
    print(f"Train shards: {len(train_shard_ids)}  Val shards: {len(val_shard_ids)}")
    print(f"Shard sizes: {shard_samples_all}")

    train_ds_full = PrecomputedShardDataset(precomputed_dir, shard_ids=train_shard_ids)
    val_ds_full = PrecomputedShardDataset(precomputed_dir, shard_ids=val_shard_ids)

    return SplitDatasets(
        train=train_ds_full,
        val=val_ds_full,
        label_list=train_ds_full.label_list,
        vocab=train_ds_full.vocab,
    )


def compute_pos_weight_from_metadata(metadata: dict) -> torch.Tensor:
    """Compute pos_weight from precomputed metadata label_sums (full dataset)."""
    label_sums = np.array(metadata["label_sums"], dtype=np.float64)
    n = metadata["num_samples"]
    pos = np.maximum(label_sums, 1.0)
    neg = n - label_sums
    return torch.tensor(neg / pos, dtype=torch.float32)


def compute_pos_weight(dataset: Dataset) -> torch.Tensor:
    """
    Compute per-label pos_weight for BCEWithLogitsLoss as (neg/pos).
    """
    ys = []
    for i in range(len(dataset)):
        _, y = dataset[i]
        ys.append(y.numpy())
    Y = np.stack(ys, axis=0)  # (N, L)
    pos = Y.sum(axis=0)
    neg = Y.shape[0] - pos
    pos = np.maximum(pos, 1.0)
    return torch.tensor(neg / pos, dtype=torch.float32)


def make_weighted_sampler(dataset: Dataset) -> WeightedRandomSampler:
    """
    Build a per-sample weight using inverse label frequency.
    For multi-label, sample weight = sum(1/freq[label]) over positive labels.
    """
    ys = []
    for i in range(len(dataset)):
        _, y = dataset[i]
        ys.append(y.numpy())
    Y = np.stack(ys, axis=0)
    freq = Y.sum(axis=0)
    freq = np.maximum(freq, 1.0)
    inv = 1.0 / freq
    weights = (Y * inv).sum(axis=1)
    weights = np.maximum(weights, 1e-6)
    return WeightedRandomSampler(weights=torch.tensor(weights, dtype=torch.double), num_samples=len(weights), replacement=True)
