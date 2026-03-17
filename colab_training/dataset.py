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
        return fen_to_tensor(row["FEN"]), labels_to_multihot(row["labels"], self.vocab)


@dataclass
class SplitDatasets:
    train: Dataset
    val: Dataset
    label_list: list[str]
    vocab: dict[str, int]


def train_val_split(parquet_path: Path, final_labels_json: Path, val_ratio: float = 0.2, seed: int = 42, sample_limit: Optional[int] = None) -> SplitDatasets:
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


def load_precomputed_metadata(precomputed_dir: Path) -> dict:
    with open(Path(precomputed_dir) / "metadata.json", "r") as f:
        return json.load(f)


def _global_index_to_shard_local(cumulative: list[int], idx: int) -> tuple[int, int]:
    for shard_id in range(len(cumulative) - 1):
        if cumulative[shard_id] <= idx < cumulative[shard_id + 1]:
            return shard_id, idx - cumulative[shard_id]
    return len(cumulative) - 2, idx - cumulative[-2]


class PrecomputedShardDataset(Dataset):
    def __init__(self, precomputed_dir: Path):
        self.dir = Path(precomputed_dir)
        self.meta = load_precomputed_metadata(self.dir)
        self.num_samples = self.meta["num_samples"]
        self.label_list = self.meta["label_vocab"]
        self.vocab = {lbl: i for i, lbl in enumerate(self.label_list)}
        self.cumulative = [0]
        for n in self.meta["shard_samples"]:
            self.cumulative.append(self.cumulative[-1] + n)
        self._cache: dict = {}
        self._cache_max_size = 1

    def __len__(self) -> int:
        return self.num_samples

    def _load_shard(self, shard_id: int) -> tuple[torch.Tensor, torch.Tensor]:
        if shard_id in self._cache:
            d = self._cache[shard_id]
            return d["X"], d["y"]
        d = torch.load(self.dir / f"shard_{shard_id:03d}.pt", map_location="cpu", weights_only=True)
        X, y = d["X"], d["y"]
        if len(self._cache) >= self._cache_max_size:
            del self._cache[next(iter(self._cache))]
        self._cache[shard_id] = {"X": X, "y": y}
        return X, y

    def __getitem__(self, idx: int) -> tuple[torch.Tensor, torch.Tensor]:
        shard_id, local_idx = _global_index_to_shard_local(self.cumulative, idx)
        X, y = self._load_shard(shard_id)
        return X[local_idx].clone(), y[local_idx].clone()


def train_val_split_precomputed(precomputed_dir: Path, val_ratio: float = 0.2, seed: int = 42) -> SplitDatasets:
    full = PrecomputedShardDataset(precomputed_dir)
    n = len(full)
    n_val = int(n * val_ratio)
    perm = torch.randperm(n, generator=torch.Generator().manual_seed(seed))
    train_ds = Subset(full, perm[n_val:].tolist())
    val_ds = Subset(full, perm[:n_val].tolist())
    return SplitDatasets(train=train_ds, val=val_ds, label_list=full.label_list, vocab=full.vocab)


def compute_pos_weight_from_metadata(metadata: dict) -> torch.Tensor:
    label_sums = np.array(metadata["label_sums"], dtype=np.float64)
    n = metadata["num_samples"]
    pos = np.maximum(label_sums, 1.0)
    return torch.tensor((n - label_sums) / pos, dtype=torch.float32)


def compute_pos_weight(dataset: Dataset) -> torch.Tensor:
    ys = [dataset[i][1].numpy() for i in range(len(dataset))]
    Y = np.stack(ys, axis=0)
    pos = Y.sum(axis=0)
    pos = np.maximum(pos, 1.0)
    return torch.tensor((Y.shape[0] - pos) / pos, dtype=torch.float32)


def make_weighted_sampler(dataset: Dataset) -> WeightedRandomSampler:
    ys = [dataset[i][1].numpy() for i in range(len(dataset))]
    Y = np.stack(ys, axis=0)
    freq = np.maximum(Y.sum(axis=0), 1.0)
    weights = (Y * (1.0 / freq)).sum(axis=1)
    weights = np.maximum(weights, 1e-6)
    return WeightedRandomSampler(weights=torch.tensor(weights, dtype=torch.double), num_samples=len(weights), replacement=True)
