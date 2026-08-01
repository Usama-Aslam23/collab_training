"""
Expand a PV move list into consecutive board positions (FEN snapshots).
"""
from __future__ import annotations

import copy

import chess


def expand_pv_to_positions(root_fen: str, pv_moves: list[chess.Move]) -> list[chess.Board]:
    """
    position[0] = root board, position[i] = after applying pv_moves[0]..pv_moves[i-1].
    So len(positions) == len(pv_moves) + 1.
    """
    boards: list[chess.Board] = []
    b = chess.Board(root_fen)
    boards.append(copy.copy(b))
    for m in pv_moves:
        if m not in b.legal_moves:
            break
        b.push(m)
        boards.append(copy.copy(b))
    return boards


def boards_to_pv_uci_line(pv_moves: list[chess.Move]) -> str:
    return " ".join(m.uci() for m in pv_moves)
