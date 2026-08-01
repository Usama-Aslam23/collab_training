"""
Canonical position identity for cache keys and opening-phase checks.

We accept either a FEN string or a comma-separated UCI list from the standard
starting position (standard chess only in v1).
"""

from __future__ import annotations

import hashlib

import chess


def parse_to_board(position: str) -> chess.Board:
    """
    Parse `position` into a Board.

    - If it contains a rank separator `/`, parse as FEN.
    - Otherwise treat as comma-separated UCI moves from the standard start.
    """
    s = position.strip()
    if not s:
        raise ValueError("Empty position")
    if "/" in s:
        return chess.Board(s)
    board = chess.Board()
    for uci in [p.strip() for p in s.split(",") if p.strip()]:
        board.push_uci(uci)
    return board


def halfmove_count(board: chess.Board) -> int:
    """Number of half-moves played from the initial position (ply 0 = 0)."""
    return len(board.move_stack)


def cache_key(provider: str, variant: str, board: chess.Board) -> str:
    """
    Stable cache key: includes provider and variant for future swap of sources.
    Uses EPD-style piece placement + side + castling + ep (no counters).
    """
    epd = board.epd()
    raw = f"{provider}|{variant}|{epd}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()
