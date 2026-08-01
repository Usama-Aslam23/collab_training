"""Material feature tests."""

from __future__ import annotations

import chess

from position_features.material import extract_material
from tests.fixtures import BISHOP_PAIR, ENDGAME_KP, OPPOSITE_BISHOPS, STARTING_FEN


def test_starting_material_equal() -> None:
    m = extract_material(chess.Board(STARTING_FEN))
    assert m["white"]["pawns"] == 8
    assert m["white"]["queens"] == 1
    assert m["black"]["knights"] == 2
    assert m["difference_cp_white_perspective"] == 0
    assert m["white_score_cp"] == m["black_score_cp"]
    # 8*100 + 2*320 + 2*330 + 2*500 + 900 = 800+640+660+1000+900 = 4000
    assert m["white_score_cp"] == 4000


def test_bishop_pair_imbalance() -> None:
    m = extract_material(chess.Board(BISHOP_PAIR))
    assert m["bishop_pair"]["white"] is True
    assert m["bishop_pair"]["black"] is False
    assert {"type": "bishop_pair_advantage", "side": "white"} in m["imbalances"]


def test_opposite_colored_bishops() -> None:
    m = extract_material(chess.Board(OPPOSITE_BISHOPS))
    assert {"type": "opposite_colored_bishops", "side": "both"} in m["imbalances"]


def test_extra_pawn() -> None:
    board = chess.Board(ENDGAME_KP)
    # Add a white pawn
    board.set_piece_at(chess.parse_square("a2"), chess.Piece.from_symbol("P"))
    m = extract_material(board)
    assert {"type": "extra_pawn", "side": "white"} in m["imbalances"]


def test_exchange_advantage() -> None:
    # White R vs Black B — classic exchange-up for white (+1R -1 minor)
    board = chess.Board("4k3/8/8/8/8/8/8/R3K3 w - - 0 1")
    board.set_piece_at(chess.parse_square("c8"), chess.Piece.from_symbol("b"))
    m = extract_material(board)
    assert m["white"]["rooks"] == 1
    assert m["black"]["bishops"] == 1
    assert {"type": "exchange_advantage", "side": "white"} in m["imbalances"]


def test_rook_versus_two_minors() -> None:
    board = chess.Board("4k3/8/8/8/8/8/8/R3K3 w - - 0 1")
    board.set_piece_at(chess.parse_square("c8"), chess.Piece.from_symbol("b"))
    board.set_piece_at(chess.parse_square("d8"), chess.Piece.from_symbol("n"))
    m = extract_material(board)
    assert {"type": "rook_versus_two_minors", "side": "white"} in m["imbalances"]


def test_knight_versus_bishop() -> None:
    board = chess.Board("4k3/8/8/8/8/8/8/4K1N1 w - - 0 1")
    board.set_piece_at(chess.parse_square("c8"), chess.Piece.from_symbol("b"))
    m = extract_material(board)
    assert {"type": "knight_versus_bishop", "side": "white"} in m["imbalances"]
