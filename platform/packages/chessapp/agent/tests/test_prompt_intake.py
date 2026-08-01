"""Tests for prompt intake (no OpenAI calls)."""

from __future__ import annotations

from chessapp.agent.prompt_intake import (
    apply_normalized_user_message,
    build_heuristic_intake,
    build_intake_payload,
    format_intake_for_coach,
    refine_intake,
    should_return_clarification,
    split_latest_user_turn,
)


def test_split_latest_user_turn() -> None:
    msgs = [
        {"role": "user", "content": "hi"},
        {"role": "assistant", "content": "hello"},
        {"role": "user", "content": "follow up"},
    ]
    prior, latest = split_latest_user_turn(msgs)
    assert len(prior) == 2
    assert latest is not None
    assert latest["content"] == "follow up"


def test_build_intake_payload_text_only_thread() -> None:
    msgs = [
        {"role": "user", "content": "analyze my game"},
        {
            "role": "assistant",
            "content": "review",
            "boards": [{"mode": "game", "game_id": 99}],
            "tool_calls": [{"name": "trainer_fetch_latest_game", "status": "ok"}],
        },
        {
            "role": "user",
            "content": "endgame?",
            "board_context": {"fen": "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"},
        },
    ]
    payload = build_intake_payload(msgs)
    assert len(payload["thread"]) == 2
    assert "boards" not in payload["thread"][1]
    assert "tool_calls" not in payload["thread"][1]
    assert payload["latest_user_message"]["content"] == "endgame?"
    assert payload["latest_user_message"]["board_context"]["fen"]


def test_refine_live_sync() -> None:
    intake = {
        "thread_relation": "new_request",
        "game_data_scope": "not_applicable",
        "game_reference": "none",
        "primary_intent": "general_coach",
        "preferred_first_tools": [],
    }
    out = refine_intake(
        intake,
        latest_text="please analyze my last game",
        has_board_context=False,
        thread_length=0,
    )
    assert out["game_data_scope"] == "live_sync"
    assert out["game_reference"] == "latest_live"
    assert "trainer_fetch_latest_game" in out["preferred_first_tools"]


def test_refine_board_position() -> None:
    intake = {
        "thread_relation": "new_request",
        "game_data_scope": "either",
        "game_reference": "latest_live",
        "position_scope": "off_board",
        "preferred_first_tools": ["trainer_fetch_latest_game"],
    }
    out = refine_intake(
        intake,
        latest_text="what is the plan here?",
        has_board_context=True,
        thread_length=2,
    )
    assert out["position_scope"] == "board_position"
    assert out["game_data_scope"] == "not_applicable"
    assert out["game_reference"] == "none"


def test_refine_continuation_short_followup() -> None:
    intake = {
        "thread_relation": "new_request",
        "ignore_prior_context": True,
        "preferred_first_tools": [],
    }
    out = refine_intake(
        intake,
        latest_text="what about the endgame?",
        has_board_context=False,
        thread_length=2,
    )
    assert out["thread_relation"] == "continuation"
    assert out["ignore_prior_context"] is False


def test_should_return_clarification() -> None:
    assert should_return_clarification(
        {
            "needs_clarification": True,
            "clarifying_question": "Which game?",
            "confidence": 0.5,
        }
    )
    assert not should_return_clarification(
        {
            "needs_clarification": True,
            "clarifying_question": "Which game?",
            "confidence": 0.9,
        }
    )


def test_apply_normalized_user_message() -> None:
    msgs = [{"role": "user", "content": " 1.e4 e5 "}]
    out = apply_normalized_user_message(
        msgs, {"normalized_user_text": "1. e4 e5"}
    )
    assert out[-1]["content"] == "1. e4 e5"


def test_refine_library_summary_intent() -> None:
    intake = {
        "thread_relation": "new_request",
        "primary_intent": "general_coach",
        "game_data_scope": "not_applicable",
        "game_reference": "none",
        "preferred_first_tools": [],
        "position_scope": "off_board",
    }
    out = refine_intake(
        intake,
        latest_text="summary of my last 100 rapid games",
        has_board_context=False,
        thread_length=0,
    )
    assert out["primary_intent"] == "recent_games_summary"
    assert out["query_constraints"]["game_limit"] == 100
    assert out["query_constraints"]["time_class"] == "rapid"
    assert "trainer_query_player_data" in out["preferred_first_tools"]


def test_refine_continuation_inherits_thread_constraints() -> None:
    intake = {
        "thread_relation": "continuation",
        "primary_intent": "general_coach",
        "game_data_scope": "cache_only",
        "game_reference": "cached_library",
        "preferred_first_tools": [],
        "position_scope": "off_board",
    }
    out = refine_intake(
        intake,
        latest_text="give me a table split by color",
        has_board_context=False,
        thread_length=2,
        thread_text="summary of my last 100 rapid games",
    )
    assert out["primary_intent"] == "recent_games_summary"
    assert out["query_constraints"]["game_limit"] == 100
    assert out["query_constraints"]["time_class"] == "rapid"
    assert out["query_constraints"]["split_by_color"] is True
    assert out["reply_style"] == "review_report"


def test_heuristic_intake_library_summary() -> None:
    out = build_heuristic_intake(
        latest_text="how am I doing in rapid? summary of last 50 games",
        thread_length=0,
    )
    assert out["primary_intent"] == "recent_games_summary"
    assert out["query_constraints"]["game_limit"] == 50
    assert out["intake_source"] == "heuristic"


def test_format_intake_for_coach() -> None:
    text = format_intake_for_coach(
        {
            "thread_relation": "continuation",
            "continuation_confidence": 0.9,
            "confidence": 0.9,
            "primary_intent": "game_review",
            "position_scope": "off_board",
            "game_data_scope": "cache_only",
            "game_reference": "descriptive",
            "ignore_prior_context": False,
            "active_topic": {"kind": "game_review", "summary": "Blitz game"},
            "carry_forward": {
                "topic_summary": "Last blitz game",
                "phase_focus": "endgame",
                "opening_name": None,
                "entities_mentioned": [],
            },
            "preferred_first_tools": ["trainer_get_game_analysis"],
            "reply_style": "review_report",
            "routing_notes": "Follow-up on endgame.",
        }
    )
    assert "Prompt intake" in text
    assert "continuation" in text
    assert "trainer_get_game_analysis" in text
