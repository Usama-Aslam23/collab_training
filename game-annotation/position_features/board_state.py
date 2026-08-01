"""Basic position state from FEN (section 6)."""

from __future__ import annotations

from typing import Any

import chess

from position_features.geometry import COLOR_NAME


def extract_board_state(board: chess.Board) -> dict[str, Any]:
    castling = {
        "white_kingside": board.has_kingside_castling_rights(chess.WHITE),
        "white_queenside": board.has_queenside_castling_rights(chess.WHITE),
        "black_kingside": board.has_kingside_castling_rights(chess.BLACK),
        "black_queenside": board.has_queenside_castling_rights(chess.BLACK),
    }
    ep = board.ep_square
    return {
        "side_to_move": COLOR_NAME[board.turn],
        "fullmove_number": board.fullmove_number,
        "halfmove_clock": board.halfmove_clock,
        "castling_rights": castling,
        "en_passant_square": chess.square_name(ep) if ep is not None else None,
        "legal_move_count": len(list(board.legal_moves)),
        "is_check": board.is_check(),
        "is_checkmate": board.is_checkmate(),
        "is_stalemate": board.is_stalemate(),
        "is_insufficient_material": board.is_insufficient_material(),
        # Repetition requires history; omit facts when unavailable.
        "is_repetition": None,
    }
