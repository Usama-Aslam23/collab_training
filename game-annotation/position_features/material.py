"""Material inventory, values, and imbalances (section 8)."""

from __future__ import annotations

from typing import Any

import chess

from position_features.geometry import COLOR_NAME, PIECE_VALUES_CP


def _counts(board: chess.Board, color: bool) -> dict[str, int]:
    return {
        "pawns": len(board.pieces(chess.PAWN, color)),
        "knights": len(board.pieces(chess.KNIGHT, color)),
        "bishops": len(board.pieces(chess.BISHOP, color)),
        "rooks": len(board.pieces(chess.ROOK, color)),
        "queens": len(board.pieces(chess.QUEEN, color)),
    }


def _score_cp(board: chess.Board, color: bool) -> int:
    total = 0
    for piece_type, value in PIECE_VALUES_CP.items():
        total += value * len(board.pieces(piece_type, color))
    return total


def _bishop_colors(board: chess.Board, color: bool) -> set[int]:
    """Return set of square colors (0 light / 1 dark) occupied by bishops of this side."""
    colors: set[int] = set()
    for sq in board.pieces(chess.BISHOP, color):
        colors.add((chess.square_rank(sq) + chess.square_file(sq)) % 2)
    return colors


def extract_material(board: chess.Board) -> dict[str, Any]:
    white = _counts(board, chess.WHITE)
    black = _counts(board, chess.BLACK)
    white_score = _score_cp(board, chess.WHITE)
    black_score = _score_cp(board, chess.BLACK)

    white_bishop_pair = white["bishops"] >= 2
    black_bishop_pair = black["bishops"] >= 2

    imbalances: list[dict[str, str]] = []
    if white_bishop_pair and not black_bishop_pair:
        imbalances.append({"type": "bishop_pair_advantage", "side": "white"})
    elif black_bishop_pair and not white_bishop_pair:
        imbalances.append({"type": "bishop_pair_advantage", "side": "black"})

    # Exchange: +1 rook for -1 minor. Also detect rook vs two minors.
    white_minors = white["knights"] + white["bishops"]
    black_minors = black["knights"] + black["bishops"]
    if white["rooks"] == black["rooks"] + 1 and white_minors + 1 == black_minors:
        imbalances.append({"type": "exchange_advantage", "side": "white"})
    elif black["rooks"] == white["rooks"] + 1 and black_minors + 1 == white_minors:
        imbalances.append({"type": "exchange_advantage", "side": "black"})
    elif white["rooks"] == black["rooks"] + 1 and white_minors + 2 == black_minors:
        imbalances.append({"type": "rook_versus_two_minors", "side": "white"})
    elif black["rooks"] == white["rooks"] + 1 and black_minors + 2 == white_minors:
        imbalances.append({"type": "rook_versus_two_minors", "side": "black"})

    if white["pawns"] == black["pawns"] + 1:
        imbalances.append({"type": "extra_pawn", "side": "white"})
    elif black["pawns"] == white["pawns"] + 1:
        imbalances.append({"type": "extra_pawn", "side": "black"})

    white_colors = _bishop_colors(board, chess.WHITE)
    black_colors = _bishop_colors(board, chess.BLACK)
    opposite = (
        white["bishops"] == 1
        and black["bishops"] == 1
        and white_colors
        and black_colors
        and white_colors != black_colors
    )
    same = (
        white["bishops"] == 1
        and black["bishops"] == 1
        and white_colors
        and black_colors
        and white_colors == black_colors
    )
    if opposite:
        imbalances.append({"type": "opposite_colored_bishops", "side": "both"})
    if same:
        imbalances.append({"type": "same_colored_bishops", "side": "both"})

    # Knight vs bishop (one side has N not B, other has B not N, same count of each type otherwise).
    if (
        white["knights"] == black["bishops"] == 1
        and white["bishops"] == black["knights"] == 0
        and white["rooks"] == black["rooks"]
        and white["queens"] == black["queens"]
    ):
        imbalances.append({"type": "knight_versus_bishop", "side": "white"})
    elif (
        black["knights"] == white["bishops"] == 1
        and black["bishops"] == white["knights"] == 0
        and white["rooks"] == black["rooks"]
        and white["queens"] == black["queens"]
    ):
        imbalances.append({"type": "knight_versus_bishop", "side": "black"})

    return {
        "white": white,
        "black": black,
        "white_score_cp": white_score,
        "black_score_cp": black_score,
        "difference_cp_white_perspective": white_score - black_score,
        "bishop_pair": {"white": white_bishop_pair, "black": black_bishop_pair},
        "imbalances": imbalances,
    }


def non_pawn_material_cp(board: chess.Board) -> int:
    """Total non-pawn material for both sides (used by phase classifier)."""
    total = 0
    for color in (chess.WHITE, chess.BLACK):
        for piece_type in (chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN):
            total += PIECE_VALUES_CP[piece_type] * len(board.pieces(piece_type, color))
    return total


def side_label(color: bool) -> str:
    return COLOR_NAME[color]
