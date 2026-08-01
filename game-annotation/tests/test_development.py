"""Development features from FEN and move history (§14)."""

from __future__ import annotations

import chess

from position_features.development import (
    extract_development,
    extract_development_from_history,
)
from position_features.extractor import extract_features
from tests.fixtures import STARTING_FEN


def test_fen_undeveloped_minors_at_start() -> None:
    board = chess.Board(STARTING_FEN)
    d = extract_development(board)
    assert set(d["white"]["undeveloped_minors_on_home"]) == {"b1", "g1", "c1", "f1"}
    assert d["white"]["king_in_center"] is True
    assert d["history_based"] is None


def test_history_absent_via_extractor() -> None:
    r = extract_features(STARTING_FEN)
    assert r["development"]["history_based"] is None
    assert r["history"]["development"] is None


def test_history_early_development() -> None:
    moves = ["e4", "e5", "Nf3", "Nc6", "Bc4", "Bc5", "O-O"]
    hist = extract_development_from_history(moves)
    assert hist is not None
    assert hist["white"]["castled"] is True
    assert hist["white"]["castling_ply"] == 7
    assert "g1->f3" in hist["white"]["developed_minors"] or any(
        "g1" in x for x in hist["white"]["developed_minors"]
    )
    assert hist["white"]["undeveloped_minors"]  # queen bishop still home
    assert "c1" in hist["white"]["undeveloped_minors"]


def test_extractor_wires_history_development() -> None:
    moves = ["e4", "e5", "Nf3", "Nc6"]
    board = chess.Board()
    for m in moves:
        board.push_san(m)
    r = extract_features(board.fen(), move_history=moves)
    assert r["history"]["move_history_supplied"] is True
    assert r["history"]["development"] is not None
    assert r["history"]["development"]["plies_replayed"] == 4
    assert r["development"]["history_based"]["white"]["developed_minors"]


def test_early_queen_counted() -> None:
    moves = ["e4", "e5", "Qh5"]  # early queen
    hist = extract_development_from_history(moves)
    assert hist is not None
    assert hist["white"]["early_queen_moves"] >= 1
