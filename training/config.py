"""Training configuration and optional data filters."""

from dataclasses import dataclass
from pathlib import Path
from typing import Optional


@dataclass
class TrainConfig:
    """Training hyperparameters and paths."""

    data_path: Path
    output_dir: Path
    epochs: int = 10
    batch_size: int = 256
    lr: float = 1e-3
    # Optional data filters for quick experiments
    min_rating: Optional[int] = None
    max_rating: Optional[int] = None
    sample_limit: Optional[int] = None  # e.g. 10000 for quick runs
    val_ratio: float = 0.1
    seed: int = 42
