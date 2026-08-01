"""Rook activity facts (section 12) — file/rank geometry only."""

from __future__ import annotations

from typing import Any

import chess

from position_features.geometry import file_char, piece_squares, rank_num, square_name
from position_features.pawn_structure import open_and_semi_open_files, pawn_squares


def _rooks_on_files(
    board: chess.Board, color: bool, files: list[str]
) -> list[dict[str, str]]:
    file_set = set(files)
    out: list[dict[str, str]] = []
    for sq in piece_squares(board, color, chess.ROOK):
        f = file_char(sq)
        if f in file_set:
            out.append({"square": sq, "file": f})
    out.sort(key=lambda r: (r["file"], r["square"][1]))
    return out


def _rooks_on_seventh(board: chess.Board, color: bool) -> list[str]:
    target = 7 if color == chess.WHITE else 2
    return [sq for sq in piece_squares(board, color, chess.ROOK) if rank_num(sq) == target]


def _pieces_between(board: chess.Board, a: int, b: int) -> bool:
    """True if any piece lies strictly between a and b on the same rank or file."""
    af, ar = chess.square_file(a), chess.square_rank(a)
    bf, br = chess.square_file(b), chess.square_rank(b)
    if af == bf:
        lo, hi = sorted([ar, br])
        for r in range(lo + 1, hi):
            if board.piece_at(chess.square(af, r)):
                return True
        return False
    if ar == br:
        lo, hi = sorted([af, bf])
        for f in range(lo + 1, hi):
            if board.piece_at(chess.square(f, ar)):
                return True
        return False
    return True  # not aligned → treat as blocked / not connected


def connected_rooks(board: chess.Board, color: bool) -> list[list[str]]:
    rooks = list(board.pieces(chess.ROOK, color))
    if len(rooks) < 2:
        return []
    pairs: list[list[str]] = []
    for i in range(len(rooks)):
        for j in range(i + 1, len(rooks)):
            a, b = rooks[i], rooks[j]
            same_line = chess.square_file(a) == chess.square_file(b) or (
                chess.square_rank(a) == chess.square_rank(b)
            )
            if same_line and not _pieces_between(board, a, b):
                pair = sorted([square_name(a), square_name(b)])
                pairs.append(pair)
    return pairs


def doubled_rooks_on_file(board: chess.Board, color: bool) -> list[dict[str, Any]]:
    by_file: dict[str, list[str]] = {}
    for sq in piece_squares(board, color, chess.ROOK):
        by_file.setdefault(file_char(sq), []).append(sq)
    out = [
        {"file": f, "squares": sorted(sqs, key=rank_num)}
        for f, sqs in by_file.items()
        if len(sqs) >= 2
    ]
    out.sort(key=lambda d: d["file"])
    return out


def rooks_behind_passed_pawns(
    board: chess.Board,
    color: bool,
    passed: list[dict[str, Any]],
) -> list[dict[str, str]]:
    """Rook on the same file as a friendly passer, behind it (toward own back rank)."""
    out: list[dict[str, str]] = []
    for pawn in passed:
        ps = pawn["square"]
        pf, pr = file_char(ps), rank_num(ps)
        for rook_sq in piece_squares(board, color, chess.ROOK):
            if file_char(rook_sq) != pf:
                continue
            rr = rank_num(rook_sq)
            if color == chess.WHITE and rr < pr:
                out.append({"square": rook_sq, "file": pf, "passed_pawn": ps})
            elif color == chess.BLACK and rr > pr:
                out.append({"square": rook_sq, "file": pf, "passed_pawn": ps})
    out.sort(key=lambda d: (d["file"], d["square"][1]))
    return out


def extract_rook_activity(board: chess.Board) -> dict[str, Any]:
    from position_features.pawn_structure import passed_pawns

    white_pawns = pawn_squares(board, chess.WHITE)
    black_pawns = pawn_squares(board, chess.BLACK)
    files = open_and_semi_open_files(white_pawns, black_pawns)
    white_passed = passed_pawns(board, white_pawns, chess.WHITE)
    black_passed = passed_pawns(board, black_pawns, chess.BLACK)

    result: dict[str, Any] = {}
    for color, label, passed in (
        (chess.WHITE, "white", white_passed),
        (chess.BLACK, "black", black_passed),
    ):
        open_key = "open"
        semi_key = "white_semi_open" if color == chess.WHITE else "black_semi_open"
        result[f"{label}_rooks_on_open_files"] = _rooks_on_files(
            board, color, files[open_key]
        )
        result[f"{label}_rooks_on_semi_open_files"] = _rooks_on_files(
            board, color, files[semi_key]
        )
        result[f"{label}_rooks_on_seventh"] = _rooks_on_seventh(board, color)
        result[f"{label}_connected_rooks"] = connected_rooks(board, color)
        result[f"{label}_doubled_rooks"] = doubled_rooks_on_file(board, color)
        result[f"{label}_rooks_behind_passed_pawns"] = rooks_behind_passed_pawns(
            board, color, passed
        )
    return result
