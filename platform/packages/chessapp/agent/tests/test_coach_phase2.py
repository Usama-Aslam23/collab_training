"""Phase 2: intent addenda, intake prefetch routing, position_brief."""

from __future__ import annotations

import asyncio

from chessapp.agent.chat import _should_prefetch_opening_line, _should_prefetch_pawn_structure
from chessapp.agent.coach_prompts import build_system_prompt, resolve_intent
from chessapp.agent.intake_prefetch import POSITION_GROUNDING_TOOLS, prefetch_enabled
from chessapp.insights.position_brief import should_include_opening_theory


def test_resolve_intent_defaults() -> None:
    assert resolve_intent(None) == "general_coach"
    assert resolve_intent({"primary_intent": "game_review"}) == "game_review"


def test_build_system_prompt_includes_intent_addendum() -> None:
    text = build_system_prompt(
        "cid-1",
        intake={"primary_intent": "game_review"},
    )
    assert "Mode: single-game review" in text
    assert "coach_brief" in text
    assert "client_id: cid-1" in text


def test_prefetch_flags_for_game_review() -> None:
    intake = {"primary_intent": "game_review", "position_scope": "off_board"}
    assert _should_prefetch_pawn_structure(intake) is False
    assert _should_prefetch_opening_line(intake) is False


def test_prefetch_flags_for_board_position() -> None:
    intake = {"primary_intent": "game_review", "position_scope": "board_position"}
    assert _should_prefetch_pawn_structure(intake) is True
    assert _should_prefetch_opening_line(intake) is True


def test_position_brief_skips_opening_rag_for_plan() -> None:
    assert should_include_opening_theory("what is the pawn structure plan here", primary_intent="position_plan") is False
    assert should_include_opening_theory("best move in the sicilian", primary_intent="opening_advice") is True


def test_prefetch_study_planning_calls_intelligence(monkeypatch) -> None:
    calls: list[str] = []

    async def fake_execute(name: str, args: dict, **kwargs: object) -> str:
        calls.append(name)
        return "{}"

    import chessapp.agent.intake_prefetch as ip

    monkeypatch.setattr(ip, "prefetch_enabled", lambda: True)
    from chessapp.agent.intake_prefetch import prefetch_for_intake

    intake = {"primary_intent": "study_planning", "position_scope": "off_board"}
    result = asyncio.run(
        prefetch_for_intake(
            intake,
            "test-client",
            execute_tool=fake_execute,
            latest_user_text="what should I study",
        )
    )
    assert calls == ["trainer_query_player_data"]


def test_position_grounding_tools_frozen() -> None:
    assert "search_opening_theory" in POSITION_GROUNDING_TOOLS
