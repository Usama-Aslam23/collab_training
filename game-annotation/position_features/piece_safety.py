"""Piece safety: attackers, defenders, hanging, pins (section 9)."""

from __future__ import annotations

from typing import Any

import chess

from position_features.geometry import (
    COLOR_NAME,
    PIECE_NAME,
    PIECE_VALUES_CP,
    attacker_refs,
    piece_ref,
    square_name,
)


def _retreat_squares(board: chess.Board, sq: int) -> list[str]:
    """
    Legal destination squares for the piece on sq.

    Uses a board copy with that piece's color to move so retreats are available
    even when evaluating the side that is not currently on turn.
    """
    piece = board.piece_at(sq)
    if piece is None:
        return []
    b = board.copy(stack=False)
    if b.turn != piece.color:
        b.turn = piece.color
        b.ep_square = None
    out: list[str] = []
    for move in b.legal_moves:
        if move.from_square == sq:
            out.append(square_name(move.to_square))
    out.sort()
    return out


def _attacked_by_lower_value(
    board: chess.Board,
    sq: int,
    piece: chess.Piece,
) -> list[dict[str, str]]:
    victim_value = PIECE_VALUES_CP[piece.piece_type]
    lower: list[dict[str, str]] = []
    for attacker_sq in board.attackers(not piece.color, sq):
        attacker = board.piece_at(attacker_sq)
        if attacker is None:
            continue
        if PIECE_VALUES_CP[attacker.piece_type] < victim_value:
            lower.append(piece_ref(board, attacker_sq))
    lower.sort(key=lambda r: (r["square"][1], r["square"][0]))
    return lower


def analyze_piece(board: chess.Board, sq: int) -> dict[str, Any] | None:
    piece = board.piece_at(sq)
    if piece is None or piece.piece_type == chess.KING:
        return None

    enemy = not piece.color
    attackers = attacker_refs(board, sq, enemy)
    defenders = attacker_refs(board, sq, piece.color)
    attacked = len(attackers) > 0
    undefended = len(defenders) == 0
    hanging = attacked and undefended
    pinned = board.is_pinned(piece.color, sq)

    return {
        "square": square_name(sq),
        "piece": PIECE_NAME[piece.piece_type],
        "color": COLOR_NAME[piece.color],
        "attackers": attackers,
        "defenders": defenders,
        "attacker_count": len(attackers),
        "defender_count": len(defenders),
        "attacked": attacked,
        "undefended": undefended,
        "loose": undefended,  # v1: loose == undefended
        "hanging": hanging,
        "pinned_to_king": pinned,
        "attacked_by_lower_value": _attacked_by_lower_value(board, sq, piece),
        "legal_retreat_squares": _retreat_squares(board, sq),
    }


def extract_piece_safety(board: chess.Board) -> dict[str, Any]:
    details: list[dict[str, Any]] = []
    white_undefended: list[str] = []
    black_undefended: list[str] = []
    white_hanging: list[str] = []
    black_hanging: list[str] = []
    white_pinned: list[str] = []
    black_pinned: list[str] = []

    for sq in chess.SQUARES:
        info = analyze_piece(board, sq)
        if info is None:
            continue
        details.append(info)
        side_undef = white_undefended if info["color"] == "white" else black_undefended
        side_hang = white_hanging if info["color"] == "white" else black_hanging
        side_pin = white_pinned if info["color"] == "white" else black_pinned
        if info["undefended"]:
            side_undef.append(info["square"])
        if info["hanging"]:
            side_hang.append(info["square"])
        if info["pinned_to_king"]:
            side_pin.append(info["square"])

    details.sort(key=lambda d: (d["color"], d["square"][1], d["square"][0]))
    for lst in (
        white_undefended,
        black_undefended,
        white_hanging,
        black_hanging,
        white_pinned,
        black_pinned,
    ):
        lst.sort(key=lambda s: (s[1], s[0]))

    return {
        "white_undefended": white_undefended,
        "black_undefended": black_undefended,
        "white_hanging": white_hanging,
        "black_hanging": black_hanging,
        "white_pinned": white_pinned,
        "black_pinned": black_pinned,
        "details": details,
    }
