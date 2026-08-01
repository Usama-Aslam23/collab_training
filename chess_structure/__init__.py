"""Pawn-structure features and position-structure classifiers (FEN-based, not opening names)."""

from chess_structure.catalog import (
    OFFICIAL_STRUCTURE_IDS,
    PLANNED_STRUCTURES,
    catalog_summary,
    structures_by_family,
)
from chess_structure.classifiers import analyze_position, classify_structures
from chess_structure.coach_payload import build_pawn_structure_payload
from chess_structure.features import extract_position_features
from chess_structure.theory import spec_for_id

__all__ = [
    "analyze_position",
    "build_pawn_structure_payload",
    "extract_position_features",
    "classify_structures",
    "spec_for_id",
    "PLANNED_STRUCTURES",
    "OFFICIAL_STRUCTURE_IDS",
    "catalog_summary",
    "structures_by_family",
]
