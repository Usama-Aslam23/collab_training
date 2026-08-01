"""Tests for prompt intake JSONL logging."""

from __future__ import annotations

import json
from pathlib import Path

from chessapp.agent import intake_log


def test_build_enriched_prompt_with_intake() -> None:
    enriched = intake_log.build_enriched_prompt(
        "try again",
        {
            "normalized_user_text": None,
            "thread_relation": "continuation",
            "primary_intent": "game_review",
            "position_scope": "off_board",
            "game_data_scope": "cache_only",
            "game_reference": "cached_library",
            "active_topic": {"kind": "game", "summary": "Recent games"},
            "carry_forward": {"topic_summary": "User wants game details"},
            "routing_notes": "Follow up on prior fetch.",
            "preferred_first_tools": ["trainer_fetch_games"],
        },
    )
    assert enriched.startswith("try again")
    assert "Routing:" in enriched
    assert "continuation" in enriched
    assert "trainer_fetch_games" in enriched


def test_build_enriched_prompt_uses_normalized() -> None:
    enriched = intake_log.build_enriched_prompt(
        "1.e4 e5",
        {"normalized_user_text": "1. e4 e5", "primary_intent": "opening_advice"},
    )
    assert enriched.startswith("1. e4 e5")


def test_log_user_and_enriched_prompt_writes_one_line(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("PROMPT_INTAKE_LOG_ENABLED", "true")
    monkeypatch.setenv("PROMPT_INTAKE_LOG_DIR", str(tmp_path))

    path = intake_log.log_user_and_enriched_prompt(
        turn_id="turn-1",
        client_id="client-a",
        session_id="sess-1",
        user_prompt="analyze my last game",
        intake={
            "primary_intent": "game_review",
            "thread_relation": "new_request",
            "game_data_scope": "live_sync",
        },
    )
    assert path is not None
    lines = Path(path).read_text(encoding="utf-8").strip().splitlines()
    assert len(lines) == 1
    row = json.loads(lines[0])
    assert row["user_prompt"] == "analyze my last game"
    assert "enriched_prompt" in row
    assert "game_review" in row["enriched_prompt"]
    assert "raw_intake" not in row
    assert "event" not in row


def test_write_disabled(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("PROMPT_INTAKE_LOG_ENABLED", "false")
    monkeypatch.setenv("PROMPT_INTAKE_LOG_DIR", str(tmp_path))
    path = intake_log.log_user_and_enriched_prompt(
        turn_id="x",
        client_id="c",
        session_id=None,
        user_prompt="hi",
        intake=None,
    )
    assert path is None
