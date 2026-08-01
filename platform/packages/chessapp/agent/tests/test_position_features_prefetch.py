"""Intake gating for pawn-structure / position-features prefetch."""

from chessapp.agent.chat import _should_prefetch_pawn_structure


def test_prefetch_for_board_position_even_on_game_review() -> None:
    intake = {
        "primary_intent": "game_review",
        "position_scope": "board_position",
    }
    assert _should_prefetch_pawn_structure(intake) is True


def test_skip_prefetch_for_game_review_off_board() -> None:
    intake = {
        "primary_intent": "game_review",
        "position_scope": "off_board",
    }
    assert _should_prefetch_pawn_structure(intake) is False


def test_prefetch_for_position_plan() -> None:
    intake = {"primary_intent": "position_plan", "position_scope": "off_board"}
    assert _should_prefetch_pawn_structure(intake) is True
