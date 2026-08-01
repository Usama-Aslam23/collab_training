"""Piece activity facts (doc.md §16) — outposts, enemy camp, long diagonals."""

from __future__ import annotations

from typing import Any

import chess

from position_features.geometry import (
    COLOR_NAME,
    square_name,
)
from position_features.mobility import analyze_piece_mobility

# Main long diagonals (square names).
LONG_DIAG_A1H8 = frozenset(
    f"{chess.FILE_NAMES[i]}{i + 1}" for i in range(8)
)
LONG_DIAG_H1A8 = frozenset(
    f"{chess.FILE_NAMES[7 - i]}{i + 1}" for i in range(8)
)


def _pawn_attacks_square(board: chess.Board, sq: int, color: bool) -> bool:
    """True if any pawn of `color` attacks `sq`."""
    return bool(board.attackers(color, sq) & board.pieces(chess.PAWN, color))


def _protected_by_friendly_pawn(board: chess.Board, sq: int, color: bool) -> bool:
    return _pawn_attacks_square(board, sq, color)


def is_knight_outpost(board: chess.Board, sq: int) -> bool:
    """
    Knight outpost: advanced, cannot be attacked by an enemy pawn, and
    protected by at least one friendly pawn.
    """
    piece = board.piece_at(sq)
    if piece is None or piece.piece_type != chess.KNIGHT:
        return False
    r = chess.square_rank(sq) + 1
    if piece.color == chess.WHITE and r < 4:
        return False
    if piece.color == chess.BLACK and r > 5:
        return False
    if _pawn_attacks_square(board, sq, not piece.color):
        return False
    return _protected_by_friendly_pawn(board, sq, piece.color)


def is_knight_in_enemy_camp(board: chess.Board, sq: int) -> bool:
    piece = board.piece_at(sq)
    if piece is None or piece.piece_type != chess.KNIGHT:
        return False
    r = chess.square_rank(sq) + 1
    if piece.color == chess.WHITE:
        return r >= 5
    return r <= 4


def _max_diagonal_ray_length(board: chess.Board, from_sq: int) -> int:
    """Longest clear diagonal ray (empty squares) from a bishop/queen."""
    best = 0
    f0, r0 = chess.square_file(from_sq), chess.square_rank(from_sq)
    for df, dr in ((-1, -1), (-1, 1), (1, -1), (1, 1)):
        length = 0
        f, r = f0 + df, r0 + dr
        while 0 <= f <= 7 and 0 <= r <= 7:
            sq = chess.square(f, r)
            occ = board.piece_at(sq)
            if occ is None:
                length += 1
                f += df
                r += dr
                continue
            # Capturable enemy counts as extending the rake by one.
            piece = board.piece_at(from_sq)
            if piece and occ.color != piece.color:
                length += 1
            break
        best = max(best, length)
    return best


def is_bishop_long_diagonal(board: chess.Board, sq: int) -> bool:
    """
    Bishop rakes a long open diagonal: sits on a main long diagonal with
    ray length >= 3, any diagonal ray of length >= 3, or is highly mobile
    along diagonals (legal mobility >= 7).
    """
    piece = board.piece_at(sq)
    if piece is None or piece.piece_type != chess.BISHOP:
        return False
    sq_name = square_name(sq)
    ray = _max_diagonal_ray_length(board, sq)
    if ray >= 3:
        return True
    on_main = sq_name in LONG_DIAG_A1H8 or sq_name in LONG_DIAG_H1A8
    if on_main and ray >= 2:
        return True
    mob = analyze_piece_mobility(board, sq)
    return bool(mob and mob["mobility_count"] >= 7)


def extract_activity(board: chess.Board) -> dict[str, Any]:
    white_outposts: list[dict[str, Any]] = []
    black_outposts: list[dict[str, Any]] = []
    white_enemy_camp: list[str] = []
    black_enemy_camp: list[str] = []
    white_long_bishops: list[dict[str, Any]] = []
    black_long_bishops: list[dict[str, Any]] = []
    low_mobility: dict[str, list[str]] = {"white": [], "black": []}
    high_mobility: dict[str, list[str]] = {"white": [], "black": []}
    trapped_candidates: dict[str, list[str]] = {"white": [], "black": []}

    for sq in chess.SQUARES:
        piece = board.piece_at(sq)
        if piece is None or piece.piece_type == chess.KING:
            continue
        color_name = COLOR_NAME[piece.color]
        sq_name = square_name(sq)

        if piece.piece_type == chess.KNIGHT:
            if is_knight_outpost(board, sq):
                entry = {
                    "square": sq_name,
                    "protected_by_pawn": True,
                    "safe_from_enemy_pawns": True,
                }
                (white_outposts if piece.color == chess.WHITE else black_outposts).append(
                    entry
                )
            if is_knight_in_enemy_camp(board, sq):
                (white_enemy_camp if piece.color == chess.WHITE else black_enemy_camp).append(
                    sq_name
                )

        if piece.piece_type == chess.BISHOP and is_bishop_long_diagonal(board, sq):
            entry = {
                "square": sq_name,
                "max_diagonal_ray": _max_diagonal_ray_length(board, sq),
                "on_main_long_diagonal": sq_name in LONG_DIAG_A1H8
                or sq_name in LONG_DIAG_H1A8,
            }
            (
                white_long_bishops if piece.color == chess.WHITE else black_long_bishops
            ).append(entry)

        mob = analyze_piece_mobility(board, sq)
        if mob is None:
            continue
        if mob["low_mobility_candidate"]:
            low_mobility[color_name].append(sq_name)
            # Trapped candidate: low mobility + attacked (doc §16.2, conservative).
            if board.is_attacked_by(not piece.color, sq):
                trapped_candidates[color_name].append(sq_name)
        if mob["high_mobility_candidate"]:
            high_mobility[color_name].append(sq_name)

    for lst in (
        white_outposts,
        black_outposts,
        white_long_bishops,
        black_long_bishops,
    ):
        lst.sort(key=lambda d: (d["square"][1], d["square"][0]))
    for lst in (
        white_enemy_camp,
        black_enemy_camp,
        low_mobility["white"],
        low_mobility["black"],
        high_mobility["white"],
        high_mobility["black"],
        trapped_candidates["white"],
        trapped_candidates["black"],
    ):
        lst.sort(key=lambda s: (s[1], s[0]))

    return {
        "knight_outposts": {"white": white_outposts, "black": black_outposts},
        "knights_in_enemy_camp": {
            "white": white_enemy_camp,
            "black": black_enemy_camp,
        },
        "bishops_on_long_diagonal": {
            "white": white_long_bishops,
            "black": black_long_bishops,
        },
        "low_mobility_pieces": low_mobility,
        "high_mobility_pieces": high_mobility,
        "trapped_piece_candidates": trapped_candidates,
    }
