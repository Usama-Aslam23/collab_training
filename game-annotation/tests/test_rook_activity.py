"""Rook activity tests."""

from __future__ import annotations

import chess

from position_features.rook_activity import connected_rooks, extract_rook_activity
from tests.fixtures import CONNECTED_ROOKS, ROOK_OPEN_C


def test_rook_on_open_file() -> None:
    r = extract_rook_activity(chess.Board(ROOK_OPEN_C))
    squares = [x["square"] for x in r["white_rooks_on_open_files"]]
    assert "c1" in squares
    assert any(x["file"] == "c" for x in r["white_rooks_on_open_files"])


def test_connected_rooks_first_rank() -> None:
    board = chess.Board(CONNECTED_ROOKS)
    pairs = connected_rooks(board, chess.WHITE)
    assert ["a1", "h1"] in pairs or any(set(p) == {"a1", "h1"} for p in pairs)


def test_connected_rooks_blocked_by_king() -> None:
    # King between rooks on first rank → not connected
    board = chess.Board("4k3/8/8/8/8/8/8/R3K2R w KQ - 0 1")
    # King on e1 is between a1 and h1
    pairs = connected_rooks(board, chess.WHITE)
    assert pairs == []


def test_rook_on_seventh() -> None:
    board = chess.Board("4k3/1R6/8/8/8/8/8/4K3 w - - 0 1")
    r = extract_rook_activity(board)
    assert "b7" in r["white_rooks_on_seventh"]


def test_doubled_rooks_on_file() -> None:
    board = chess.Board("4k3/8/8/8/8/2R5/8/2R1K3 w - - 0 1")
    r = extract_rook_activity(board)
    assert any(d["file"] == "c" and set(d["squares"]) == {"c1", "c3"} for d in r["white_doubled_rooks"])


def test_semi_open_file_rook() -> None:
    # White rook on e-file, no white pawn on e, black has e7
    board = chess.Board("4k3/4p3/8/8/8/8/8/4RK2 w - - 0 1")
    r = extract_rook_activity(board)
    squares = [x["square"] for x in r["white_rooks_on_semi_open_files"]]
    assert "e1" in squares
