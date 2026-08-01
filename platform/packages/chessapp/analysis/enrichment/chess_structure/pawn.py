"""Low-level pawn geometry helpers (color-aware, FEN-agnostic)."""

from __future__ import annotations

import chess

FILES = "abcdefgh"
QUEENSIDE_FILES = frozenset("abc")
KINGSIDE_FILES = frozenset("fgh")
CENTER_FILES = frozenset("de")


def square_name(sq: int) -> str:
    return chess.square_name(sq)


def file_char(sq_name: str) -> str:
    return sq_name[0]


def rank_num(sq_name: str) -> int:
    return int(sq_name[1])


def pawn_squares(board: chess.Board, color: bool) -> list[str]:
    out: list[str] = []
    for sq in chess.SQUARES:
        piece = board.piece_at(sq)
        if piece and piece.piece_type == chess.PAWN and piece.color == color:
            out.append(square_name(sq))
    out.sort(key=lambda s: (rank_num(s), file_char(s)))
    return out


def pawns_by_file(pawns: list[str]) -> dict[str, list[str]]:
    by_file: dict[str, list[str]] = {f: [] for f in FILES}
    for sq in pawns:
        by_file[file_char(sq)].append(sq)
    return {f: sorted(v, key=rank_num) for f, v in by_file.items() if v}


def adjacent_files(file_: str) -> list[str]:
    idx = FILES.index(file_)
    out: list[str] = []
    if idx > 0:
        out.append(FILES[idx - 1])
    if idx < 7:
        out.append(FILES[idx + 1])
    return out


def forward_rank(color: bool, sq_name: str) -> int:
    """Rank one step forward for this pawn (toward promotion)."""
    r = rank_num(sq_name)
    return r + 1 if color == chess.WHITE else r - 1


def is_on_queenside(file_: str) -> bool:
    return file_ in QUEENSIDE_FILES


def is_on_kingside(file_: str) -> bool:
    return file_ in KINGSIDE_FILES


def isolani_d_pawn(pawns: list[str], color: bool) -> str | None:
    """
    Isolated Queen's Pawn (Isolani): sole friendly d-pawn, no e-file pawn.

    A c-file pawn is allowed only if more advanced than the d-pawn (…c5 + d4 lever).
    Panov-style c5+d4 is excluded.
    """
    by_file = {file_char(p): p for p in pawns}
    if "d" not in by_file or "e" in by_file:
        return None
    if sum(1 for f in by_file if f == "d") != 1:
        return None
    d_sq = by_file["d"]
    if "c" in by_file:
        c_sq = by_file["c"]
        dr, cr = rank_num(d_sq), rank_num(c_sq)
        if color == chess.WHITE:
            if cr <= dr:
                return None
            if cr >= 5 and dr == 4:
                return None
        elif cr >= dr:
            return None
        elif cr <= 4 and dr == 5:
            return None
    return d_sq
