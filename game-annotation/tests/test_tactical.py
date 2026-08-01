"""Tactical basics: candidates always; ChessGrammar verify mocked."""

from __future__ import annotations

from unittest.mock import patch

import chess

from position_features.tactical import extract_candidate_motifs, extract_tactical_basics
from tests.fixtures import HANGING_QUEEN, PINNED_KNIGHT, STARTING_FEN


# Knight on c3 forks king e4 and rook a4.
FORK_KNIGHT = "8/8/8/8/r3k3/2N5/8/4K3 w - - 0 1"


def test_pin_candidate_from_pinned_knight() -> None:
    board = chess.Board(PINNED_KNIGHT)
    motifs = extract_candidate_motifs(board)
    pins = [m for m in motifs if m["motif"] == "absolute_pin"]
    assert pins
    assert any(m["evidence"]["square"] == "e7" for m in pins)


def test_hanging_candidate() -> None:
    board = chess.Board(HANGING_QUEEN)
    motifs = extract_candidate_motifs(board)
    hang = [m for m in motifs if m["motif"] == "hanging_piece"]
    assert any(m["evidence"].get("square") == "d1" for m in hang)


def test_fork_candidate_knight() -> None:
    board = chess.Board(FORK_KNIGHT)
    motifs = extract_candidate_motifs(board)
    forks = [m for m in motifs if m["motif"] == "fork"]
    assert forks
    assert any(m["evidence"]["square"] == "c3" for m in forks)


def test_verify_false_skips_api() -> None:
    r = extract_tactical_basics(chess.Board(STARTING_FEN), verify=False)
    assert r["verification"]["requested"] is False
    assert r["verification"]["attempted"] is False
    assert r["verified_motifs"] == []
    assert isinstance(r["candidate_motifs"], list)


def test_verify_success_mocked() -> None:
    board = chess.Board(PINNED_KNIGHT)
    fake = [{"pattern": "pin", "side": "white", "pinned_square": "e7"}]
    with patch(
        "position_features.tactical.extract_tactics_from_fen",
        return_value=fake,
    ) as mock_api:
        r = extract_tactical_basics(board, verify=True, chessgrammar_api_key="test")
    mock_api.assert_called_once()
    assert r["verification"]["ok"] is True
    assert r["verified_motifs"][0]["motif"] == "pin"
    assert r["verified_motifs"][0]["source"] == "chessgrammar"
    assert r["candidate_motifs"]  # candidates kept


def test_verify_failure_keeps_candidates() -> None:
    from position_features.chessgrammar_client import ChessGrammarError

    board = chess.Board(PINNED_KNIGHT)
    with patch(
        "position_features.tactical.extract_tactics_from_fen",
        side_effect=ChessGrammarError("down"),
    ):
        r = extract_tactical_basics(board, verify=True)
    assert r["verification"]["ok"] is False
    assert r["verification"]["error"]
    assert r["verified_motifs"] == []
    assert r["candidate_motifs"]
