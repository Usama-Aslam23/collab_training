"""
Encode a FEN string into a tensor representation for CNN training.
Tensor shape: (NUM_PLANES, 8, 8). Planes: pieces (0-11), side (12), castling (13-16), attacks (17-18), check (19), pinned (20-21).
"""

from __future__ import annotations

import chess
import torch

NUM_PLANES = 22
PIECE_TO_PLANE_WHITE = {"P": 0, "N": 1, "B": 2, "R": 3, "Q": 4, "K": 5}
PIECE_TO_PLANE_BLACK = {"p": 6, "n": 7, "b": 8, "r": 9, "q": 10, "k": 11}


def _square_to_rc(square: chess.Square) -> tuple[int, int]:
    file = chess.square_file(square)
    rank = chess.square_rank(square)
    return 7 - rank, file


def fen_to_tensor(fen: str) -> torch.Tensor:
    board = chess.Board(fen)
    out = torch.zeros(NUM_PLANES, 8, 8, dtype=torch.float32)
    piece_map = board.piece_map()
    attacked_white: set = set()
    attacked_black: set = set()
    for square, piece in piece_map.items():
        row, col = _square_to_rc(square)
        sym = piece.symbol()
        plane = PIECE_TO_PLANE_WHITE.get(sym) if piece.color == chess.WHITE else PIECE_TO_PLANE_BLACK.get(sym)
        if plane is not None:
            out[plane, row, col] = 1.0
        attacked = board.attacks(square)
        if piece.color == chess.WHITE:
            attacked_white.update(attacked)
        else:
            attacked_black.update(attacked)
        if piece.color == chess.WHITE and board.is_pinned(chess.WHITE, square):
            out[20, row, col] = 1.0
        elif piece.color == chess.BLACK and board.is_pinned(chess.BLACK, square):
            out[21, row, col] = 1.0
    for sq in attacked_white:
        r, c = _square_to_rc(sq)
        out[17, r, c] = 1.0
    for sq in attacked_black:
        r, c = _square_to_rc(sq)
        out[18, r, c] = 1.0
    out[12, :, :] = 1.0 if board.turn == chess.WHITE else 0.0
    if board.has_kingside_castling_rights(chess.WHITE):
        out[13, :, :] = 1.0
    if board.has_queenside_castling_rights(chess.WHITE):
        out[14, :, :] = 1.0
    if board.has_kingside_castling_rights(chess.BLACK):
        out[15, :, :] = 1.0
    if board.has_queenside_castling_rights(chess.BLACK):
        out[16, :, :] = 1.0
    if board.is_check():
        out[19, :, :] = 1.0
    return out
