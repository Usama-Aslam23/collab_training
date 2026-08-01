"""Center control facts (section 17)."""

from __future__ import annotations

from typing import Any

import chess

from position_features.geometry import (
    CENTER_SQUARES,
    COLOR_NAME,
    PIECE_NAME,
    attacker_refs,
)


def _occupant(board: chess.Board, sq: str) -> str | None:
    piece = board.piece_at(chess.parse_square(sq))
    if piece is None:
        return None
    return f"{COLOR_NAME[piece.color]}_{PIECE_NAME[piece.piece_type]}"


def extract_center(board: chess.Board) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for sq in CENTER_SQUARES:
        sq_int = chess.parse_square(sq)
        white_atts = attacker_refs(board, sq_int, chess.WHITE)
        black_atts = attacker_refs(board, sq_int, chess.BLACK)
        white_pawn_control = [
            a for a in white_atts if a["piece"] == "pawn"
        ]
        black_pawn_control = [
            a for a in black_atts if a["piece"] == "pawn"
        ]
        out[sq] = {
            "occupied_by": _occupant(board, sq),
            "white_attackers": [f"{a['square']}_{a['piece']}" for a in white_atts],
            "black_attackers": [f"{a['square']}_{a['piece']}" for a in black_atts],
            "white_attacker_count": len(white_atts),
            "black_attacker_count": len(black_atts),
            "pawn_control": {
                "white": [a["square"] for a in white_pawn_control],
                "black": [a["square"] for a in black_pawn_control],
            },
            "control_difference_white_perspective": len(white_atts) - len(black_atts),
        }
    return out
