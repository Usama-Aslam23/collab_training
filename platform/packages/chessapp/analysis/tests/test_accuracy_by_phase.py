"""Tests for per-phase accuracy aggregation."""

from __future__ import annotations

from chessapp.analysis.services.game_insights.accuracy import compute_accuracy_by_phase


def test_compute_accuracy_by_phase_groups_moves() -> None:
    positions = [
        {"ply_number": 0, "eval_cp": 0, "side_to_move": "white"},
        {
            "ply_number": 1,
            "eval_cp": 0,
            "move_uci": "e2e4",
            "best_move_uci": "e2e4",
            "phase": "opening",
            "side_to_move": "black",
        },
        {
            "ply_number": 2,
            "eval_cp": 10,
            "move_uci": "e7e5",
            "best_move_uci": "e7e5",
            "phase": "opening",
            "side_to_move": "white",
        },
        {
            "ply_number": 3,
            "eval_cp": 5,
            "move_uci": "g1f3",
            "best_move_uci": "d2d4",
            "phase": "middlegame",
            "side_to_move": "black",
        },
    ]
    phases = {
        "opening_end_move": 1,
        "segments": [
            {"phase": "opening", "from_move": 1, "to_move": 1},
            {"phase": "middlegame", "from_move": 2, "to_move": 2},
        ],
    }
    by_phase = compute_accuracy_by_phase(positions, phases)
    assert by_phase["opening"]["white"] == 100.0
    assert by_phase["opening"]["black"] == 100.0
    assert by_phase["middlegame"]["white"] == 100.0
    assert by_phase["endgame"]["white"] is None
