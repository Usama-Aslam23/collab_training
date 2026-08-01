"""Convert half-move plies to full-move numbers for user-facing insights."""

from __future__ import annotations


def ply_to_move_number(ply: int) -> int | None:
    """Full-move number (1 = 1. e4 …). Ply 0 → None (start position)."""
    if ply <= 0:
        return None
    return (ply + 1) // 2


def move_number_to_ply(move: int, *, after_full_move: bool = True) -> int:
    """Map full-move number to ply (end of that full move by default)."""
    if move < 1:
        return 0
    return 2 * move if after_full_move else 2 * move - 1
