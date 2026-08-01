"""Deterministic chess position feature extraction (FEN → structured facts)."""

from __future__ import annotations

from position_features.extractor import extract_features
from position_features.version import FEATURE_EXTRACTOR_VERSION

__all__ = ["FEATURE_EXTRACTOR_VERSION", "extract_features"]
