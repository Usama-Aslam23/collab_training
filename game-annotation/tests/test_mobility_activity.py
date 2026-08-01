"""Mobility, activity, and backward-pawn tests."""

from __future__ import annotations

import chess

from position_features.activity import (
    extract_activity,
    is_bishop_long_diagonal,
    is_knight_in_enemy_camp,
    is_knight_outpost,
)
from position_features.extractor import extract_features
from position_features.mobility import analyze_piece_mobility, extract_mobility
from position_features.pawn_structure import extract_pawn_structure


def test_starting_knight_mobility() -> None:
    board = chess.Board()
    mob = analyze_piece_mobility(board, chess.parse_square("b1"))
    assert mob is not None
    assert mob["piece"] == "knight"
    assert mob["mobility_count"] == 2  # a3, c3
    assert set(mob["legal_destinations"]) == {"a3", "c3"}


def test_blocked_bishop_low_mobility() -> None:
    # Bishop on c1 blocked by own pawns in the opening
    board = chess.Board()
    mob = analyze_piece_mobility(board, chess.parse_square("c1"))
    assert mob is not None
    assert mob["mobility_count"] == 0
    assert mob["low_mobility_candidate"] is True
    assert "d2_white_pawn" in mob["blocked_by"] or any(
        "d2" in b for b in mob["blocked_by"]
    )


def test_side_mobility_totals_positive() -> None:
    m = extract_mobility(chess.Board())
    assert m["side_totals"]["white"] > 0
    assert m["side_totals"]["black"] > 0


def test_knight_outpost_protected_and_safe() -> None:
    # White Nc5 protected by b4/d4, no black pawn can attack c5
    board = chess.Board("4k3/8/2p5/2N5/1P1P4/8/8/4K3 w - - 0 1")
    assert is_knight_outpost(board, chess.parse_square("c5"))
    act = extract_activity(board)
    assert any(o["square"] == "c5" for o in act["knight_outposts"]["white"])


def test_knight_not_outpost_if_enemy_pawn_can_attack() -> None:
    # Black pawn on b6 attacks c5
    board = chess.Board("4k3/8/1p6/2N5/1P1P4/8/8/4K3 w - - 0 1")
    assert not is_knight_outpost(board, chess.parse_square("c5"))


def test_knight_in_enemy_camp() -> None:
    board = chess.Board("4k3/8/8/2N5/8/8/8/4K3 w - - 0 1")
    assert is_knight_in_enemy_camp(board, chess.parse_square("c5"))
    board2 = chess.Board("4k3/8/8/8/2n5/8/8/4K3 w - - 0 1")
    assert is_knight_in_enemy_camp(board2, chess.parse_square("c4"))


def test_bishop_long_diagonal_on_main() -> None:
    board = chess.Board("4k3/8/8/8/8/8/8/B3K3 w - - 0 1")
    assert is_bishop_long_diagonal(board, chess.parse_square("a1"))
    act = extract_activity(board)
    assert any(b["square"] == "a1" for b in act["bishops_on_long_diagonal"]["white"])


def test_low_mobility_trapped_rook() -> None:
    # Black rook a8 from a real submission shape — few legal exits
    board = chess.Board("rb1r2k1/pp3pp1/2n4p/3p4/8/1P2P1P1/PB2BP1P/2RR2K1 b - - 0 1")
    mob = analyze_piece_mobility(board, chess.parse_square("a8"))
    assert mob is not None
    assert mob["mobility_count"] <= 1
    act = extract_activity(board)
    assert "a8" in act["low_mobility_pieces"]["black"]


def test_high_mobility_central_knight() -> None:
    board = chess.Board("4k3/8/8/3N4/8/8/8/4K3 w - - 0 1")
    mob = analyze_piece_mobility(board, chess.parse_square("d5"))
    assert mob is not None
    assert mob["mobility_count"] >= 7
    assert mob["high_mobility_candidate"] is True


def test_backward_pawn_detection() -> None:
    # From endgame submission: white b2 is backward
    board = chess.Board("8/8/4pk1p/2B2pp1/p2P1P2/Pb2K1P1/1P5P/8 b - - 0 1")
    p = extract_pawn_structure(board)
    assert "b2" in p["backward"]["white"]


def test_backward_not_isolated() -> None:
    # Lone d4 is isolated, not backward
    board = chess.Board("4k3/8/8/8/3P4/8/8/4K3 w - - 0 1")
    p = extract_pawn_structure(board)
    assert "d4" in p["isolated"]["white"]
    assert "d4" not in p["backward"]["white"]


def test_extractor_includes_mobility_and_activity() -> None:
    r = extract_features("4k3/8/8/2N5/1P1P4/8/8/4K3 w - - 0 1")
    assert "mobility" in r and "activity" in r
    assert r["feature_extractor_version"] == "1.4.0"
    assert any(o["square"] == "c5" for o in r["activity"]["knight_outposts"]["white"])
