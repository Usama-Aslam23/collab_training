"""Piece-level mobility facts (doc.md §15)."""

from __future__ import annotations

from typing import Any

import chess

from position_features.geometry import (
    CENTER_SQUARES,
    COLOR_NAME,
    PIECE_NAME,
    file_char,
    rank_num,
    square_name,
)

CENTER_SET = frozenset(CENTER_SQUARES)
LOW_MOBILITY_MAX = 1
HIGH_MOBILITY_MIN = 7  # knights often top out near 8; 7+ is clearly active


def _enemy_half(color: bool, sq: str) -> bool:
    r = rank_num(sq)
    return r >= 5 if color == chess.WHITE else r <= 4


def _blocked_by_label(board: chess.Board, sq_int: int) -> str:
    piece = board.piece_at(sq_int)
    if piece is None:
        return square_name(sq_int)
    return f"{square_name(sq_int)}_{COLOR_NAME[piece.color]}_{PIECE_NAME[piece.piece_type]}"


def _slider_blocked_by(board: chess.Board, from_sq: int, piece: chess.Piece) -> list[str]:
    """Friendly pieces directly adjacent on rays that stop this slider."""
    if piece.piece_type not in (chess.BISHOP, chess.ROOK, chess.QUEEN):
        return []
    directions: list[tuple[int, int]] = []
    if piece.piece_type in (chess.BISHOP, chess.QUEEN):
        directions.extend([(-1, -1), (-1, 1), (1, -1), (1, 1)])
    if piece.piece_type in (chess.ROOK, chess.QUEEN):
        directions.extend([(-1, 0), (1, 0), (0, -1), (0, 1)])

    blocked: list[str] = []
    f0, r0 = chess.square_file(from_sq), chess.square_rank(from_sq)
    for df, dr in directions:
        f, r = f0 + df, r0 + dr
        if not (0 <= f <= 7 and 0 <= r <= 7):
            continue
        sq = chess.square(f, r)
        occ = board.piece_at(sq)
        if occ and occ.color == piece.color:
            blocked.append(_blocked_by_label(board, sq))
    blocked.sort()
    return blocked


def _legal_destinations(board: chess.Board, from_sq: int, color: bool) -> list[str]:
    b = board.copy(stack=False)
    if b.turn != color:
        b.turn = color
        b.ep_square = None
    dests = [
        square_name(m.to_square) for m in b.legal_moves if m.from_square == from_sq
    ]
    dests.sort(key=lambda s: (rank_num(s), file_char(s)))
    return dests


def analyze_piece_mobility(board: chess.Board, sq: int) -> dict[str, Any] | None:
    piece = board.piece_at(sq)
    if piece is None or piece.piece_type == chess.KING:
        return None

    sq_name = square_name(sq)
    attacked = [square_name(t) for t in board.attacks(sq)]
    attacked.sort(key=lambda s: (rank_num(s), file_char(s)))

    empty_reachable: list[str] = []
    capturable: list[str] = []
    for t_name in attacked:
        t = chess.parse_square(t_name)
        occ = board.piece_at(t)
        if occ is None:
            empty_reachable.append(t_name)
        elif occ.color != piece.color:
            capturable.append(t_name)

    legal_dests = _legal_destinations(board, sq, piece.color)
    # Mobility count: legal destinations (pins / check respected).
    mobility_count = len(legal_dests)
    center_reached = [s for s in legal_dests if s in CENTER_SET]
    enemy_half = [s for s in legal_dests if _enemy_half(piece.color, s)]

    return {
        "square": sq_name,
        "piece": PIECE_NAME[piece.piece_type],
        "color": COLOR_NAME[piece.color],
        "attacked_squares": attacked,
        "empty_reachable_squares": empty_reachable,
        "capturable_enemy_squares": capturable,
        "legal_destinations": legal_dests,
        "mobility_count": mobility_count,
        "center_squares_reached": center_reached,
        "enemy_half_squares_reached": enemy_half,
        "blocked_by": _slider_blocked_by(board, sq, piece),
        "low_mobility_candidate": mobility_count <= LOW_MOBILITY_MAX,
        "high_mobility_candidate": mobility_count >= HIGH_MOBILITY_MIN,
    }


def extract_mobility(board: chess.Board) -> dict[str, Any]:
    details: list[dict[str, Any]] = []
    for sq in chess.SQUARES:
        info = analyze_piece_mobility(board, sq)
        if info is not None:
            details.append(info)
    details.sort(key=lambda d: (d["color"], d["square"][1], d["square"][0]))

    def side_sum(color_name: str) -> int:
        return sum(d["mobility_count"] for d in details if d["color"] == color_name)

    low_w = [d["square"] for d in details if d["low_mobility_candidate"] and d["color"] == "white"]
    low_b = [d["square"] for d in details if d["low_mobility_candidate"] and d["color"] == "black"]
    high_w = [d["square"] for d in details if d["high_mobility_candidate"] and d["color"] == "white"]
    high_b = [d["square"] for d in details if d["high_mobility_candidate"] and d["color"] == "black"]
    return {
        "details": details,
        "side_totals": {"white": side_sum("white"), "black": side_sum("black")},
        "low_mobility_candidates": {"white": low_w, "black": low_b},
        "high_mobility_candidates": {"white": high_w, "black": high_b},
    }
