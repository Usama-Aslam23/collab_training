"""
Encode a FEN string into a tensor representation for CNN training.

Tensor shape: (NUM_PLANES, 8, 8) where row 0 is rank 8 and col 0 is file 'a'.

Planes (22 total):
  0-5:    White pieces   [P, N, B, R, Q, K]
  6-11:   Black pieces   [p, n, b, r, q, k]
  12:     Side to move (all 1s if white to move else 0s)
  13-16:  Castling rights (all 1s if present):
            13 white kingside, 14 white queenside, 15 black kingside, 16 black queenside
  17:     Squares attacked by White (1 if attacked)
  18:     Squares attacked by Black (1 if attacked)
  19:     Check status (all 1s if side-to-move is in check else 0s)
  20:     Pinned White pieces (1 on pinned white piece squares)
  21:     Pinned Black pieces (1 on pinned black piece squares)
"""

from __future__ import annotations

import chess
import torch


NUM_PLANES = 22

# Piece order for white and black: P N B R Q K
PIECE_TO_PLANE_WHITE = {"P": 0, "N": 1, "B": 2, "R": 3, "Q": 4, "K": 5}
PIECE_TO_PLANE_BLACK = {"p": 6, "n": 7, "b": 8, "r": 9, "q": 10, "k": 11}


def _square_to_rc(square: chess.Square) -> tuple[int, int]:
    """Map python-chess square (a1=0) to tensor (row 0=rank8)."""
    file = chess.square_file(square)  # 0..7 (a..h)
    rank = chess.square_rank(square)  # 0..7 (1..8)
    row = 7 - rank
    col = file
    return row, col


def fen_to_tensor(fen: str) -> torch.Tensor:
    board = chess.Board(fen)
    out = torch.zeros(NUM_PLANES, 8, 8, dtype=torch.float32)
    piece_map = board.piece_map()

    # Piece planes (0-11), attacked squares (17-18), and pinned (20-21) in one pass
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

    # Side to move (plane 12)
    out[12, :, :] = 1.0 if board.turn == chess.WHITE else 0.0

    # Castling rights (planes 13-16)
    if board.has_kingside_castling_rights(chess.WHITE):
        out[13, :, :] = 1.0
    if board.has_queenside_castling_rights(chess.WHITE):
        out[14, :, :] = 1.0
    if board.has_kingside_castling_rights(chess.BLACK):
        out[15, :, :] = 1.0
    if board.has_queenside_castling_rights(chess.BLACK):
        out[16, :, :] = 1.0

    # Check status (plane 19)
    if board.is_check():
        out[19, :, :] = 1.0

    return out
