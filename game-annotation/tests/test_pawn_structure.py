"""Pawn structure and file tests — thorough edge coverage."""

from __future__ import annotations

import chess
import pytest

from position_features.pawn_structure import (
    connected_passed_pawns,
    doubled_pawn_groups,
    extract_pawn_structure,
    isolated_pawns,
    open_and_semi_open_files,
    pawn_chains,
    pawn_islands,
    pawn_majorities,
    passed_pawns,
)
from tests.fixtures import (
    CHAIN_C3_D4,
    CONNECTED_PASSED,
    DOUBLED_C,
    ISOLATED_D4,
    LOCKED_CENTER,
    OPEN_AND_SEMI,
    PASSED_A5,
    QS_MAJORITY,
    STARTING_FEN,
    TWO_ISLANDS,
)


def test_starting_pawns_one_island_each() -> None:
    p = extract_pawn_structure(chess.Board(STARTING_FEN))
    assert p["white_pawns"] == [f"{f}2" for f in "abcdefgh"]
    assert p["pawn_islands"]["white"]["count"] == 1
    assert p["pawn_islands"]["black"]["count"] == 1
    assert p["isolated"]["white"] == []
    assert p["doubled"]["white"] == []
    assert p["passed"]["white"] == []
    assert p["files"]["open"] == []


def test_isolated_d_pawn() -> None:
    p = extract_pawn_structure(chess.Board(ISOLATED_D4))
    assert p["isolated"]["white"] == ["d4"]
    # Doc §10.6: no enemy pawns ahead on c/d/e → passed as well
    assert any(x["square"] == "d4" for x in p["passed"]["white"])
    assert p["passed"]["white"][0]["distance_to_promotion"] == 4


def test_doubled_c_pawns() -> None:
    groups = doubled_pawn_groups(["c2", "c3"])
    assert groups == [{"file": "c", "count": 2, "squares": ["c2", "c3"]}]
    p = extract_pawn_structure(chess.Board(DOUBLED_C))
    assert p["doubled"]["white"][0]["count"] == 2
    assert set(p["doubled_squares"]["white"]) == {"c2", "c3"}


def test_tripled_pawns() -> None:
    groups = doubled_pawn_groups(["e2", "e3", "e4"])
    assert groups[0]["count"] == 3


def test_passed_pawn_blocked_by_adjacent_enemy() -> None:
    # Black pawn on b6 blocks white a5 from being passed
    board = chess.Board("4k3/8/1p6/P7/8/8/8/4K3 w - - 0 1")
    p = extract_pawn_structure(board)
    assert p["passed"]["white"] == []


def test_passed_a_pawn_clear() -> None:
    p = extract_pawn_structure(chess.Board(PASSED_A5))
    assert p["passed"]["white"][0]["square"] == "a5"
    assert p["passed"]["white"][0]["distance_to_promotion"] == 3


def test_connected_passed() -> None:
    board = chess.Board(CONNECTED_PASSED)
    white = ["a5", "b5"]
    passed = passed_pawns(board, white, chess.WHITE)
    conn = connected_passed_pawns(passed)
    assert conn == [["a5", "b5"]]


def test_pawn_chain_support() -> None:
    chains = pawn_chains(["c3", "d4"], chess.WHITE)
    assert chains == [{"pawn": "d4", "supported_by": ["c3"]}]
    p = extract_pawn_structure(chess.Board(CHAIN_C3_D4))
    assert p["chains"]["white"] == [{"pawn": "d4", "supported_by": ["c3"]}]


def test_pawn_islands_two() -> None:
    islands = pawn_islands(["a2", "b2", "c2", "f2", "g2"])
    assert islands["count"] == 2
    assert islands["islands"] == [["a", "b", "c"], ["f", "g"]]
    p = extract_pawn_structure(chess.Board(TWO_ISLANDS))
    assert p["pawn_islands"]["white"]["count"] == 2


def test_open_and_semi_open_files() -> None:
    p = extract_pawn_structure(chess.Board(OPEN_AND_SEMI))
    assert "e" in p["files"]["open"]
    assert "c" in p["files"]["white_semi_open"]  # no white pawn, black has c7
    assert "a" in p["files"]["black_semi_open"]  # white has a2, no black


def test_locked_center() -> None:
    p = extract_pawn_structure(chess.Board(LOCKED_CENTER))
    assert p["center"]["locked"] is True
    assert p["center"]["state"] == "closed_center"


def test_no_central_pawns() -> None:
    board = chess.Board("4k3/pppp1ppp/8/8/8/8/PPPP1PPP/4K3 w - - 0 1")
    # Clear e-file pawns already; also clear d
    board.remove_piece_at(chess.parse_square("d2"))
    board.remove_piece_at(chess.parse_square("d7"))
    p = extract_pawn_structure(board)
    assert p["center"]["state"] == "no_central_pawns"


def test_queenside_majority() -> None:
    maj = pawn_majorities(
        ["a2", "b2", "c2", "h2"],
        ["a7", "b7", "h7"],
    )
    assert maj["queenside"]["majority"] == "white"
    assert maj["queenside"]["white"] == 3
    assert maj["queenside"]["black"] == 2
    p = extract_pawn_structure(chess.Board(QS_MAJORITY))
    assert p["majorities"]["queenside"]["majority"] == "white"


def test_isolated_edge_a_pawn() -> None:
    # No b-pawn: both a2 and c2 are isolated (gap on b)
    assert set(isolated_pawns(["a2", "c2"])) == {"a2", "c2"}
    # With b2 connecting them, none are isolated
    assert isolated_pawns(["a2", "b2", "c2"]) == []


def test_open_file_helpers_symmetry() -> None:
    files = open_and_semi_open_files(["a2"], ["h7"])
    assert files["open"] == list("bcdefg")
    assert files["white_semi_open"] == ["h"]
    assert files["black_semi_open"] == ["a"]


@pytest.mark.parametrize(
    "fen,side,square",
    [
        (PASSED_A5, "white", "a5"),
        ("4k3/8/8/8/8/8/7p/4K3 b - - 0 1", "black", "h2"),
    ],
)
def test_passed_parametrized(fen: str, side: str, square: str) -> None:
    p = extract_pawn_structure(chess.Board(fen))
    squares = [x["square"] for x in p["passed"][side]]
    assert square in squares
