"""Board-state extraction tests."""

from __future__ import annotations

import chess

from position_features.board_state import extract_board_state
from position_features.extractor import extract_features
from tests.fixtures import STARTING_FEN


def test_starting_position_basics() -> None:
    board = chess.Board(STARTING_FEN)
    s = extract_board_state(board)
    assert s["side_to_move"] == "white"
    assert s["fullmove_number"] == 1
    assert s["halfmove_clock"] == 0
    assert s["legal_move_count"] == 20
    assert s["is_check"] is False
    assert s["is_checkmate"] is False
    assert s["is_stalemate"] is False
    assert s["is_insufficient_material"] is False
    assert s["en_passant_square"] is None
    assert s["castling_rights"]["white_kingside"] is True
    assert s["castling_rights"]["black_queenside"] is True
    assert s["is_repetition"] is None  # no history


def test_check_and_checkmate() -> None:
    mate = chess.Board("6k1/6Q1/6K1/8/8/8/8/8 b - - 0 1")
    assert mate.is_checkmate()
    s = extract_board_state(mate)
    assert s["is_check"] is True
    assert s["is_checkmate"] is True
    assert s["legal_move_count"] == 0


def test_stalemate() -> None:
    board = chess.Board("7k/5Q2/8/8/8/8/8/6K1 b - - 0 1")
    s = extract_board_state(board)
    assert s["is_stalemate"] is True
    assert s["is_checkmate"] is False
    assert s["legal_move_count"] == 0


def test_en_passant_square() -> None:
    board = chess.Board()
    board.push_san("e4")
    board.push_san("a6")
    board.push_san("e5")
    board.push_san("d5")
    s = extract_board_state(board)
    assert s["en_passant_square"] == "d6"


def test_invalid_fen_raises() -> None:
    import pytest

    with pytest.raises(ValueError, match="Invalid position"):
        extract_features("8/8/8/8/8/8/8/8 w - - 0 1")  # no kings


def test_black_to_move() -> None:
    board = chess.Board()
    board.push_san("e4")
    s = extract_board_state(board)
    assert s["side_to_move"] == "black"
    assert s["fullmove_number"] == 1
