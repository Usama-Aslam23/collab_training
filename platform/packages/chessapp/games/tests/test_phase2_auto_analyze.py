"""Tests for Phase 2 completion gates and sync defaults."""

from __future__ import annotations

from chessapp.games.schemas import SyncGamesRequest
from chessapp.games.services.imported_game_snapshot import insights_complete


def test_analyze_after_sync_defaults_true() -> None:
    body = SyncGamesRequest()
    assert body.analyze_after_sync is True


def test_insights_complete_requires_evals_even_if_status_complete() -> None:
    detail = {
        "insights_status": "complete",
        "insights": {"accuracy": {"white": 90.0}},
        "positions": [
            {"ply_number": 0, "eval_cp": 20},
            {"ply_number": 1, "eval_cp": None, "mate_score": None},
        ],
    }
    assert insights_complete(detail) is False


def test_insights_complete_ok_with_evals_and_insights() -> None:
    detail = {
        "insights_status": "complete",
        "insights": {"accuracy": {"white": 90.0}},
        "positions": [
            {"ply_number": 0, "eval_cp": 20},
            {"ply_number": 1, "mate_score": -2},
        ],
    }
    assert insights_complete(detail) is True


def test_insights_complete_false_while_processing() -> None:
    detail = {
        "insights_status": "processing",
        "insights": {"accuracy": {"white": 90.0}},
        "positions": [{"ply_number": 0, "eval_cp": 0}],
    }
    assert insights_complete(detail) is False
