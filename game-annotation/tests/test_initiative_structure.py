"""Initiative, space, tension, bad bishop, overextended pawn tests."""

from __future__ import annotations

import chess

from position_features import extract_features
from position_features.initiative import extract_initiative
from position_features.structure_extras import (
    central_tension,
    extract_space,
    is_bad_bishop,
    is_king_exposed,
    overextended_pawns,
)


def test_initiative_includes_forcing_counts() -> None:
    board = chess.Board("6k1/5ppp/8/8/8/8/5PPP/4Q1K1 w - - 0 1")
    init = extract_initiative(board)
    assert init["white"]["checkmates"] >= 1
    assert init["white"]["forcing_move_count"] >= 1


def test_queen_attack_detection() -> None:
    # White queen attacks black queen on d1 if present and undefended
    board = chess.Board("4k3/8/8/8/8/8/8/3qK2Q w - - 0 1")
    init = extract_initiative(board)
    assert init["white"]["queen_attack_count"] >= 1


def test_loose_piece_attack_on_hanging_queen() -> None:
    board = chess.Board("4k3/8/8/8/8/8/8/3qK3 w - - 0 1")
    init = extract_initiative(board)
    assert init["white"]["loose_major_piece_attack_count"] >= 1


def test_central_tension_slav_style() -> None:
    board = chess.Board("rn1q1rk1/pb3ppp/1p2pn2/2pp4/2PP4/P1NBPP2/1P4PP/R1BQK2R w KQ - 0 1")
    tension = central_tension(board)
    assert tension["present"] is True
    assert tension["pair_count"] >= 1


def test_bad_bishop_blocked_by_own_pawns() -> None:
    board = chess.Board("rn1q1rk1/pb3ppp/1p2pn2/2pp4/2PP4/P1NBPP2/1P4PP/R1BQK2R w KQ - 0 1")
    assert is_bad_bishop(board, chess.parse_square("c1"))


def test_space_advantage_black_occupation() -> None:
    board = chess.Board("r4rk1/5pp1/2n5/p1p3N1/2npRB2/P7/1P3PKP/R7 b - - 0 1")
    space = extract_space(board)
    assert space["advantage"] == "black"
    assert len(space["black"]["occupied_enemy_half"]) >= 2


def test_overextended_black_c4() -> None:
    board = chess.Board("r1b1qn1k/pp4p1/1n3r1p/8/2p1BB2/P1N1P2P/1PQ2PP1/R2R2K1 w - - 0 1")
    over = overextended_pawns(board, chess.BLACK)
    assert any(p["square"] == "c4" for p in over)


def test_king_exposed_black() -> None:
    board = chess.Board("3q1r2/pp3kn1/3pbNp1/4p1P1/2r1Pp2/5N2/PP1Q1P2/1K4RR w - - 0 1")
    assert is_king_exposed(board, chess.BLACK) is True


def test_extractor_v12_keys() -> None:
    r = extract_features("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1")
    assert r["feature_extractor_version"] == "1.4.0"
    assert "initiative" in r
    assert "space" in r
    assert "central_tension" in r
    assert "bad_bishops" in r
    assert "overextended_pawns" in r
    assert "king_exposed" in r
