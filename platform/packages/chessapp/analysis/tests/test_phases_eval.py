"""Tests for phase boundary evals and opening standing."""

from __future__ import annotations

import chess

from chessapp.analysis.services.game_insights.phases import (
    eval_cp_at_move,
    opening_standing_from_eval,
    phase_boundary_evals,
)


def _positions_with_evals() -> list[dict]:
    board = chess.Board()
    positions = [{"ply_number": 0, "fen": board.fen(), "eval_cp": 20}]
    evals = [25, 30, 40, 50, 60]
    for i, san in enumerate(["e4", "e5", "Nf3", "Nc6", "Bb5"], start=1):
        board.push_san(san)
        positions.append(
            {
                "ply_number": i,
                "fen": board.fen(),
                "eval_cp": evals[i - 1],
            }
        )
    return positions


def test_eval_cp_at_move_after_full_move() -> None:
    positions = _positions_with_evals()
    assert eval_cp_at_move(positions, 2, after_full_move=True) == 50
    assert eval_cp_at_move(positions, 3, after_full_move=False) == 60


def test_phase_boundary_evals() -> None:
    positions = _positions_with_evals()
    phases = {
        "opening_end_move": 2,
        "middlegame_start_move": 3,
        "endgame_start_move": None,
    }
    boundary = phase_boundary_evals(positions, phases)
    assert boundary["opening_end_cp_white"] == 50
    assert boundary["middlegame_start_cp_white"] == 60
    assert boundary["endgame_start_cp_white"] is None


def test_opening_standing_from_eval() -> None:
    assert opening_standing_from_eval(0, "white") == "equal"
    assert opening_standing_from_eval(50, "white") == "better"
    assert opening_standing_from_eval(50, "black") == "worse"
    assert opening_standing_from_eval(-20, "black", equal_threshold_cp=30) == "equal"
