"""FEN pawn-structure classification + structure theory excerpts."""

from __future__ import annotations

from typing import Any

from chessapp.analysis.enrichment.chess_structure.coach_payload import build_pawn_structure_payload


def analyze_pawn_structure(fen: str, **kwargs: Any) -> dict[str, Any]:
    return build_pawn_structure_payload(fen.strip(), **kwargs)
