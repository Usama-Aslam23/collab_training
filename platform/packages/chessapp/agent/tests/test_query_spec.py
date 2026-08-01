"""Tests for dynamic player-data query spec resolution."""

from __future__ import annotations

import asyncio

from chessapp.agent.intake_prefetch import prefetch_for_intake, resolve_prefetch_plan
from chessapp.agent.query_constraints import detect_game_limit
from chessapp.agent.query_spec import resolve_player_data_spec, spec_to_tool_calls


def test_detect_game_limit_from_user_text() -> None:
    assert detect_game_limit("summary of last 100 rapid games") == 100
    assert detect_game_limit("my past 50 games") == 50
    assert detect_game_limit("opening stats") is None


def test_resolve_spec_uses_explicit_limit_and_scope_label() -> None:
    intake = {"primary_intent": "recent_games_summary", "position_scope": "off_board"}
    spec = resolve_player_data_spec(intake, "summary of last 100 rapid games")
    assert spec is not None
    assert spec["limit"] == 100
    assert spec["filters"].get("time_class") == "rapid"
    assert "100" in spec["scope_label"]
    assert "Rapid" in spec["scope_label"]


def test_resolve_opening_stats_spec_splits_color() -> None:
    intake = {"primary_intent": "study_planning", "position_scope": "off_board"}
    spec = resolve_player_data_spec(intake, "opening stats for all my synced games in a table")
    assert spec is not None
    assert spec["split_by_color"] is True
    assert "opening_tree" in spec["group_by"]
    calls = spec_to_tool_calls(spec)
    assert calls[0][0] == "trainer_query_player_data"


def test_resolve_structure_spec() -> None:
    intake = {"primary_intent": "study_planning", "position_scope": "off_board"}
    spec = resolve_player_data_spec(intake, "pawn structure performance breakdown")
    assert spec is not None
    assert "structure" in spec["group_by"]


def test_prefetch_plan_uses_dynamic_query_not_fixed_recipe() -> None:
    intake = {"primary_intent": "study_planning", "position_scope": "off_board"}
    plan, calls = resolve_prefetch_plan(intake, "what should I study")
    assert plan == "player_data_query"
    assert calls[0][0] == "trainer_query_player_data"


def test_prefetch_game_review_still_uses_fetch() -> None:
    intake = {
        "primary_intent": "game_review",
        "game_reference": "latest_live",
        "game_data_scope": "live_sync",
        "position_scope": "off_board",
    }
    plan, calls = resolve_prefetch_plan(intake, "review my last game")
    assert plan == "latest_game_live"
    assert calls[0][0] == "trainer_fetch_latest_game"


def test_prefetch_study_runs_player_data_query(monkeypatch) -> None:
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
    assert result[0][0] == "trainer_query_player_data"
    assert "spec" in result[0][1]
