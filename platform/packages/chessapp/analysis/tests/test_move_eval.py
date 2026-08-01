"""Tests for move_eval (cp loss, dampening, best-move tolerance)."""

from chessapp.analysis.core.config import settings
from chessapp.analysis.services.move_eval import (
    analyze_move,
    classify_move,
    effective_cp_loss,
    is_engine_best_move,
    mover_advantage_cp,
    raw_cp_loss,
)


def test_is_engine_best_move():
    assert is_engine_best_move("e2e4", "e2e4")
    assert is_engine_best_move("E2E4", "e2e4")
    assert not is_engine_best_move("d2d4", "e2e4")


def test_raw_cp_loss_white_and_black():
    assert raw_cp_loss(50, 20, white_moved=True) == 30
    assert raw_cp_loss(50, 80, white_moved=True) == 0
    assert raw_cp_loss(-30, 10, white_moved=False) == 40
    assert raw_cp_loss(0, 0, white_moved=True) == 0


def test_mover_advantage():
    assert mover_advantage_cp(600, white_moved=True) == 600
    assert mover_advantage_cp(600, white_moved=False) == -600


def test_effective_cp_loss_dampens_when_winning():
    assert effective_cp_loss(100, 400) == 100
    assert effective_cp_loss(100, 500) == 100
    dampened = effective_cp_loss(100, 900)
    assert 45 <= dampened <= 55
    assert effective_cp_loss(100, -900) == dampened


def test_classify_move_engine_best():
    assert classify_move(50, played_uci="g1f3", best_uci="g1f3") == "best"


def test_classify_move_within_tolerance():
    tol = settings.BEST_MOVE_TOLERANCE_CP
    assert classify_move(tol, advantage=0) == "best"
    assert classify_move(tol + 1, advantage=0) is None
    assert classify_move(100, advantage=0) == "inaccuracy"


def test_classify_move_dampened_avoids_inaccuracy():
    # Raw 20 cp slip but already +900 up → dampened to 10 → best (within tolerance)
    tag = classify_move(20, advantage=900, played_uci="a2a3", best_uci="b2b4")
    assert tag == "best"
    # Same advantage without dampening would still be fine
    assert classify_move(20, advantage=0, played_uci="a2a3", best_uci="b2b4") is None


def test_analyze_move_uses_best_move_field():
    positions = [
        {
            "ply_number": 0,
            "eval_cp": 20,
            "side_to_move": "white",
            "move_uci": None,
            "best_move_uci": "e2e4",
        },
        {
            "ply_number": 1,
            "game_position_id": 1,
            "eval_cp": 25,
            "side_to_move": "black",
            "move_uci": "e2e4",
            "best_move_uci": "e2e4",
        },
    ]
    result = analyze_move(positions, 1)
    assert result is not None
    assert result["tag_type"] == "best"
    assert result["raw_cp_loss"] == 0
