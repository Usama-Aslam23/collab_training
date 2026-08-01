"""Lichess explorer must not run during Stockfish analysis — only on explicit/view paths."""

import inspect

from chessapp.analysis.core.config import Settings


def test_opening_bulk_enrich_default_disabled():
    assert Settings().OPENING_ENRICH_GAME_DETAIL is False


def test_insights_pipeline_uses_minimal_opening_enrich_not_bulk():
    from chessapp.analysis.services.game_insights import pipeline

    src = inspect.getsource(pipeline._process_game_with_session)
    assert "enrich_opening_for_insights" in src
    assert "enrich_game_positions" not in src
    src_sqlite = inspect.getsource(pipeline._process_game_sqlite)
    assert "enrich_opening_for_insights" in src_sqlite
    assert "enrich_game_positions" not in src_sqlite


def test_opening_insights_enrich_default_enabled():
    assert Settings().OPENING_ENRICH_INSIGHTS is True
