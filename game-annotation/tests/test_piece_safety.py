"""Piece safety tests — hanging, pins, lower-value attacks, retreats."""

from __future__ import annotations

import chess

from position_features.piece_safety import analyze_piece, extract_piece_safety
from tests.fixtures import HANGING_QUEEN, PINNED_KNIGHT, STARTING_FEN


def test_starting_position_no_hanging_non_pawns_edge() -> None:
    """At start, pieces are defended; pawns on edge ranks may be undefended."""
    s = extract_piece_safety(chess.Board(STARTING_FEN))
    # No hanging pieces: nothing is both attacked and undefended at the start
    assert s["white_hanging"] == []
    assert s["black_hanging"] == []


def test_hanging_queen() -> None:
    s = extract_piece_safety(chess.Board(HANGING_QUEEN))
    assert "d1" in s["black_hanging"]
    assert "d1" in s["black_undefended"]
    detail = next(d for d in s["details"] if d["square"] == "d1")
    assert detail["hanging"] is True
    assert detail["attacked"] is True
    assert detail["attacker_count"] >= 1
    assert detail["defender_count"] == 0
    assert detail["piece"] == "queen"
    # Queen should have retreat squares when black to move (computed via turn flip)
    assert len(detail["legal_retreat_squares"]) > 0


def test_pinned_knight_absolute() -> None:
    board = chess.Board(PINNED_KNIGHT)
    assert board.is_pinned(chess.BLACK, chess.parse_square("e7"))
    s = extract_piece_safety(board)
    assert "e7" in s["black_pinned"]
    detail = next(d for d in s["details"] if d["square"] == "e7")
    assert detail["pinned_to_king"] is True
    # Knight cannot legally move off the pin line to escape check-giving discovery
    # (any move that leaves king in check is illegal)
    for dest in detail["legal_retreat_squares"]:
        # All legal moves must stay on the e-file
        assert dest[0] == "e"


def test_attacked_by_lower_value_pawn_vs_knight() -> None:
    # White pawn c4 attacks black knight on d5
    board = chess.Board("4k3/8/8/3n4/2P5/8/8/4K3 w - - 0 1")
    info = analyze_piece(board, chess.parse_square("d5"))
    assert info is not None
    assert info["attacked"] is True
    assert any(a["piece"] == "pawn" for a in info["attacked_by_lower_value"])


def test_defended_piece_not_hanging() -> None:
    # Black knight on d5 attacked by white pawn c4 but defended by black pawn e6
    board = chess.Board("4k3/8/4p3/3n4/2P5/8/8/4K3 w - - 0 1")
    info = analyze_piece(board, chess.parse_square("d5"))
    assert info is not None
    assert info["attacked"] is True
    assert info["undefended"] is False
    assert info["hanging"] is False
    assert info["defender_count"] >= 1


def test_kings_excluded_from_details() -> None:
    s = extract_piece_safety(chess.Board(HANGING_QUEEN))
    assert all(d["piece"] != "king" for d in s["details"])


def test_loose_equals_undefended_v1() -> None:
    s = extract_piece_safety(chess.Board(HANGING_QUEEN))
    for d in s["details"]:
        assert d["loose"] == d["undefended"]
