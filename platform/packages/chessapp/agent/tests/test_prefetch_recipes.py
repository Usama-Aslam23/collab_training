"""Tests for prefetch recipe resolution and intake prefetch execution."""

from __future__ import annotations

import asyncio

from chessapp.agent.intake_prefetch import prefetch_for_intake
from chessapp.agent.prefetch_recipes import detect_opening_filter, resolve_prefetch_recipe


def test_detect_opening_filter() -> None:
    assert detect_opening_filter("how is my Slav as black") == "slav"
    assert detect_opening_filter("sicilian najdorf") == "sicilian"


def test_resolve_study_by_color() -> None:
    intake = {
        "primary_intent": "study_planning",
        "position_scope": "off_board",
        "prefetch_scope": "by_color",
    }
    name, calls = resolve_prefetch_recipe(
        intake,
        "opening stats for all my synced games",
    )
    assert name == "study_by_color"
    tools = [c[0] for c in calls]
    assert tools.count("trainer_query_performance") == 3
    assert "trainer_get_player_report" in tools


def test_resolve_opening_focus() -> None:
    intake = {"primary_intent": "study_planning", "position_scope": "off_board"}
    name, calls = resolve_prefetch_recipe(intake, "how did I do in the Sicilian as black")
    assert name == "opening_focus"
    perf = [c for c in calls if c[0] == "trainer_query_performance"]
    assert len(perf) == 3
    assert any(a.get("opening") == "sicilian" for _, a in perf)


def test_resolve_latest_game_live() -> None:
    intake = {
        "primary_intent": "game_review",
        "game_reference": "latest_live",
        "game_data_scope": "live_sync",
        "position_scope": "off_board",
    }
    name, calls = resolve_prefetch_recipe(intake, "review my last game")
    assert name == "latest_game_live"
    assert calls[0][0] == "trainer_fetch_latest_game"


def test_resolve_library_game_pick() -> None:
    intake = {
        "primary_intent": "game_review",
        "game_reference": "cached_library",
        "game_data_scope": "cache_only",
        "position_scope": "off_board",
    }
    name, calls = resolve_prefetch_recipe(intake, "review one of my imported games")
    assert name == "library_game_pick"
    assert any(c[0] == "trainer_fetch_games" for c in calls)


def test_resolve_continuation_more_detail() -> None:
    intake = {
        "primary_intent": "study_planning",
        "thread_relation": "continuation",
        "prefetch_recipe": "continuation_more_detail",
        "reply_style": "review_report",
        "position_scope": "off_board",
    }
    name, calls = resolve_prefetch_recipe(intake, "no, give me a table for all games")
    assert name == "continuation_more_detail"
    assert len([c for c in calls if c[0] == "trainer_query_performance"]) == 3


def test_prefetch_study_planning_uses_dynamic_query(monkeypatch) -> None:
    calls: list[str] = []

    async def fake_execute(name: str, args: dict, **kwargs: object) -> str:
        calls.append(name)
        return "{}"

    import chessapp.agent.intake_prefetch as ip

    monkeypatch.setattr(ip, "prefetch_enabled", lambda: True)

    intake = {"primary_intent": "study_planning", "position_scope": "off_board"}
    result = asyncio.run(
        prefetch_for_intake(
            intake,
            "test-client",
            execute_tool=fake_execute,
            latest_user_text="what should I study next",
        )
    )
    assert intake.get("prefetch_plan_applied") == "player_data_query"
    assert calls == ["trainer_query_player_data"]
    assert "spec" in result[0][1]


def test_prefetch_skips_board_position() -> None:
    async def fake_execute(name: str, args: dict, **kwargs: object) -> str:
        return "{}"

    intake = {"primary_intent": "position_plan", "position_scope": "board_position"}
    result = asyncio.run(
        prefetch_for_intake(
            intake,
            "test-client",
            execute_tool=fake_execute,
            latest_user_text="what is the plan here",
        )
    )
    assert result == []
