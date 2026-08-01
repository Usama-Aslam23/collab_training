"""Board geometry helpers (color-aware, FEN-agnostic). Copied/adapted for isolation."""

from __future__ import annotations

import chess

FILES = "abcdefgh"
QUEENSIDE_FILES = frozenset("abc")
KINGSIDE_FILES = frozenset("fgh")
CENTER_FILES = frozenset("de")
CENTER_SQUARES = ("d4", "e4", "d5", "e5")

PIECE_VALUES_CP = {
    chess.PAWN: 100,
    chess.KNIGHT: 320,
    chess.BISHOP: 330,
    chess.ROOK: 500,
    chess.QUEEN: 900,
    chess.KING: 0,
}

PIECE_NAME = {
    chess.PAWN: "pawn",
    chess.KNIGHT: "knight",
    chess.BISHOP: "bishop",
    chess.ROOK: "rook",
    chess.QUEEN: "queen",
    chess.KING: "king",
}

COLOR_NAME = {chess.WHITE: "white", chess.BLACK: "black"}


def square_name(sq: int) -> str:
    return chess.square_name(sq)


def file_char(sq_name: str) -> str:
    return sq_name[0]


def rank_num(sq_name: str) -> int:
    return int(sq_name[1])


def parse_board(board_or_fen: chess.Board | str) -> chess.Board:
    if isinstance(board_or_fen, chess.Board):
        return board_or_fen.copy(stack=False)
    return chess.Board(board_or_fen)


def piece_squares(board: chess.Board, color: bool, piece_type: int) -> list[str]:
    out = [square_name(sq) for sq in board.pieces(piece_type, color)]
    out.sort(key=lambda s: (rank_num(s), file_char(s)))
    return out


def pawn_squares(board: chess.Board, color: bool) -> list[str]:
    return piece_squares(board, color, chess.PAWN)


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


def square_in_front(color: bool, sq: str) -> str | None:
    r = rank_num(sq) + (1 if color == chess.WHITE else -1)
    if r < 1 or r > 8:
        return None
    return f"{file_char(sq)}{r}"


def adjacent_squares(sq: str) -> list[str]:
    """King-adjacent squares that exist on the board (excludes the square itself)."""
    sq_int = chess.parse_square(sq)
    f, r = chess.square_file(sq_int), chess.square_rank(sq_int)
    out: list[str] = []
    for df in (-1, 0, 1):
        for dr in (-1, 0, 1):
            if df == 0 and dr == 0:
                continue
            nf, nr = f + df, r + dr
            if 0 <= nf <= 7 and 0 <= nr <= 7:
                out.append(chess.square_name(chess.square(nf, nr)))
    out.sort(key=lambda s: (rank_num(s), file_char(s)))
    return out


def king_zone(king_sq: str) -> list[str]:
    """King square plus all adjacent valid squares."""
    zone = [king_sq, *adjacent_squares(king_sq)]
    return sorted(set(zone), key=lambda s: (rank_num(s), file_char(s)))


def piece_ref(board: chess.Board, sq: str | int) -> dict[str, str]:
    sq_int = chess.parse_square(sq) if isinstance(sq, str) else sq
    piece = board.piece_at(sq_int)
    if piece is None:
        raise ValueError(f"No piece on {square_name(sq_int)}")
    return {
        "square": square_name(sq_int),
        "piece": PIECE_NAME[piece.piece_type],
        "color": COLOR_NAME[piece.color],
    }


def attacker_refs(board: chess.Board, sq: str | int, color: bool) -> list[dict[str, str]]:
    sq_int = chess.parse_square(sq) if isinstance(sq, str) else sq
    refs: list[dict[str, str]] = []
    for attacker_sq in board.attackers(color, sq_int):
        refs.append(piece_ref(board, attacker_sq))
    refs.sort(key=lambda r: (r["square"][1], r["square"][0]))
    return refs
