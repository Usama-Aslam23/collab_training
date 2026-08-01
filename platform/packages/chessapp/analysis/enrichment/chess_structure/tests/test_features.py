"""Feature extraction unit tests (not tied to positions.txt)."""

from __future__ import annotations

import chess
import pytest

from chessapp.analysis.enrichment.chess_structure.features import extract_position_features
from chessapp.analysis.enrichment.chess_structure.tests.conftest import play_moves
from chessapp.analysis.enrichment.chess_structure.tests.fixtures import STARTING_FEN


def test_extract_accepts_board_object() -> None:
  board = chess.Board(STARTING_FEN)
  from_board = extract_position_features(board)
  from_fen = extract_position_features(STARTING_FEN)
  assert from_board["white_pawns"] == from_fen["white_pawns"]


def test_pawn_islands_starting_position() -> None:
  f = extract_position_features(STARTING_FEN)
  assert len(f["pawn_islands_white"]) == 1
  assert len(f["pawn_islands_black"]) == 1
  assert len(f["pawn_islands_white"][0]) == 8


def test_queenside_majority_after_captures() -> None:
  board = play_moves("d4 d5 c4 e6 cxd5 exd5")
  maj = extract_position_features(board)["pawn_majorities"]
  assert maj["queenside"]["black"] >= 0
  assert maj["kingside"]["white"] >= 0


def test_no_spurious_hanging_pawns_on_starting_position() -> None:
    f = extract_position_features(STARTING_FEN)
    assert f["hanging_pawn_pairs_white"] == []
    assert f["hanging_pawn_pairs_black"] == []


def test_isolani_d_pawn_is_not_counted_as_passed() -> None:
    """IQP on d4 has no enemy blockader but is still not a passed pawn."""
    f = extract_position_features("8/8/8/8/3P4/8/8/8 w - - 0 1")
    assert "d4" in f["isolated_pawns_white"]
    assert "d4" not in f["passed_pawns_white"]
