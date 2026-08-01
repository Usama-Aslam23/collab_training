"""In-process calls into the analysis package (no HTTP self-hop)."""

from __future__ import annotations

import asyncio
from typing import Any

from sqlalchemy import select

from chessapp.analysis.db.database import SessionLocal as AnalysisSessionLocal
from chessapp.analysis.models.game import Game
from chessapp.analysis.services.game_analysis_queries import (
    get_game_positions_with_analysis,
    get_mistake_tags_for_game_positions,
)
from chessapp.analysis.services.game_insights.tasks import process_game_background
from chessapp.analysis.services.pgn_ingestion import ingest_pgn
from chessapp.analysis.services.position_themes import attach_themes_to_positions
from chessapp.analysis.services.opening import get_opening_service
from chessapp.analysis.services.structure_enrichment import enrich_game_position_structures
from chessapp.analysis.core.config import settings as analysis_settings
from chessapp.shared.models.user import User


async def _game_detail_dict(
    db,
    game: Game,
    *,
    enrich_opening: bool,
    include_themes: bool,
) -> dict[str, Any]:
    from chessapp.analysis.services.game_insights.pipeline import (
        annotate_positions_with_phase,
        load_insights,
    )

    positions = get_game_positions_with_analysis(db, game.id)
    gp_ids = [p["game_position_id"] for p in positions]
    tags_by_gp = get_mistake_tags_for_game_positions(db, gp_ids)
    for p in positions:
        tag = tags_by_gp.get(p["game_position_id"])
        p["tag_type"] = tag["tag_type"] if tag else None
        p["cp_loss"] = tag["cp_loss"] if tag else None
    if include_themes:
        attach_themes_to_positions(db, positions, fetch_missing=False)
    if enrich_opening:
        opening_svc = get_opening_service(db)
        await opening_svc.enrich_game_positions(positions)
    if analysis_settings.STRUCTURE_ENRICH_GAME_DETAIL:
        enrich_game_position_structures(positions)
    insights = load_insights(game)
    annotate_positions_with_phase(positions, insights)
    return {
        "id": game.id,
        "white_player": game.white_player,
        "black_player": game.black_player,
        "result": game.result,
        "source": game.source,
        "played_at": game.played_at.isoformat() if game.played_at else None,
        "opening_name": game.opening_name,
        "time_control": game.time_control,
        "raw_pgn": game.raw_pgn,
        "insights_status": game.insights_status,
        "insights": insights.model_dump(mode="json") if insights is not None else None,
        "positions": positions,
    }


def _ensure_analysis_user(db, user_id: int) -> None:
    if db.get(User, user_id) is None:
        raise LookupError(f"User {user_id} not found")


def import_pgn_sync(
    pgn: str,
    *,
    user_id: int,
    source: str,
    source_game_id: str | None = None,
    opening_name: str | None = None,
    auto_analyze: bool = False,
) -> dict:
    db = AnalysisSessionLocal()
    try:
        _ensure_analysis_user(db, user_id)
        result = ingest_pgn(
            session=db,
            user_id=user_id,
            raw_pgn=pgn,
            source=source,
            source_game_id=source_game_id,
            opening_name=opening_name,
        )
        game_id = int(result["game_id"])
        db.commit()
        if auto_analyze:
            from chessapp.analysis.core.config import settings as analysis_settings

            if analysis_settings.STOCKFISH_PATH:
                process_game_background(game_id)
            else:
                db2 = AnalysisSessionLocal()
                try:
                    game = db2.get(Game, game_id)
                    if game:
                        game.insights_status = "failed"
                        game.insights_error = "STOCKFISH_PATH is not configured"
                        db2.commit()
                finally:
                    db2.close()
        game = db.get(Game, game_id)
        status = game.insights_status if game else "pending"
        return {"game_id": game_id, "insights_status": status}
    finally:
        db.close()


async def import_pgn(
    pgn: str,
    *,
    user_id: int,
    source: str,
    source_game_id: str | None = None,
    opening_name: str | None = None,
    auto_analyze: bool = False,
) -> dict:
    return await asyncio.to_thread(
        import_pgn_sync,
        pgn,
        user_id=user_id,
        source=source,
        source_game_id=source_game_id,
        opening_name=opening_name,
        auto_analyze=auto_analyze,
    )


async def fetch_game_detail(
    game_id: int,
    *,
    fast: bool = True,
    include_themes: bool = True,
) -> dict[str, Any]:
    db = AnalysisSessionLocal()
    try:
        game = db.execute(select(Game).where(Game.id == game_id)).scalars().first()
        if game is None:
            raise LookupError("Analysis game not found")
        return await _game_detail_dict(
            db,
            game,
            enrich_opening=not fast,
            include_themes=include_themes,
        )
    finally:
        db.close()


def run_analysis_sync(game_id: int) -> None:
    """Run Stockfish pipeline synchronously (batch worker and blocking API flows)."""
    from chessapp.analysis.services.game_insights.pipeline import process_game
    from chessapp.analysis.services.game_insights.tasks import reset_stale_processing

    reset_stale_processing(game_id, force=True)

    db = AnalysisSessionLocal()
    try:
        process_game(db, game_id)
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def process_game_sync(game_id: int, *, background: bool = True) -> dict:
    from chessapp.analysis.core.config import settings as analysis_settings

    if not analysis_settings.STOCKFISH_PATH:
        raise RuntimeError("STOCKFISH_PATH is not configured on the analysis server")

    if background:
        db = AnalysisSessionLocal()
        try:
            game = db.get(Game, game_id)
            if game is None:
                raise LookupError("Analysis game not found")
            game.insights_status = "pending"
            db.commit()
            process_game_background(game_id)
            return {"game_id": game_id, "message": "Game processing queued"}
        finally:
            db.close()

    run_analysis_sync(game_id)
    return {"game_id": game_id, "message": "Game processing complete"}


async def process_game(game_id: int, *, background: bool = True) -> dict:
    return await asyncio.to_thread(process_game_sync, game_id, background=background)
