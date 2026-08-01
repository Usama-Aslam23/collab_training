"""
Full game processing pipeline: Stockfish → mistakes → tactical motifs (ChessGrammar) →
opening variation → phases → accuracy.

Single entrypoint for import/sync flows. Keeps orchestration isolated from API routers.
"""

from __future__ import annotations

import asyncio
import json
import logging
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.core.config import settings
from app.models.game import Game
from app.models.game_position import GamePosition
from app.schemas.game_insights import (
    AccuracyInsight,
    GameInsightsPayload,
    MistakeSummaryInsight,
    MotifCount,
    MotifHighlight,
    OpeningVariationInsight,
    PhaseSegment,
    PhasesInsight,
    TacticalMotifsInsight,
)
from app.services.game_analysis_queries import (
    get_game_positions_with_analysis,
    get_mistake_tags_for_game_positions,
)
from app.services.game_insights.accuracy import compute_accuracy
from app.services.game_insights.motifs import enrich_tactical_motifs
from app.services.game_insights.opening import build_opening_variation
from app.services.game_insights.move_numbers import ply_to_move_number
from app.services.game_insights.phases import compute_phases, phase_at_ply
from app.services.move_quality import compute_move_quality_tags_for_game
from app.services.opening import get_opening_service
from app.services.stockfish_analysis import analyze_positions_parallel

logger = logging.getLogger(__name__)


def _mistake_summary(tags_by_gp: dict[int, dict[str, Any]]) -> dict[str, int]:
    counts = {"blunders": 0, "mistakes": 0, "inaccuracies": 0}
    for tag in tags_by_gp.values():
        t = tag.get("tag_type")
        if t == "blunder":
            counts["blunders"] += 1
        elif t == "mistake":
            counts["mistakes"] += 1
        elif t == "inaccuracy":
            counts["inaccuracies"] += 1
    return counts


def _run_stockfish(session: Session, game_id: int) -> None:
    if not settings.STOCKFISH_PATH:
        raise ValueError("STOCKFISH_PATH is not configured")
    stmt = (
        select(GamePosition)
        .where(GamePosition.game_id == game_id)
        .order_by(GamePosition.ply_number)
        .options(joinedload(GamePosition.position))
    )
    game_positions = session.execute(stmt).scalars().unique().all()
    depth = settings.ANALYSIS_DEPTH
    items = [(gp.position.id, gp.position.fen_full, gp.position.fen_key) for gp in game_positions]
    analyze_positions_parallel(session, items, depth)


async def _enrich_opening(session: Session, positions: list[dict[str, Any]]) -> None:
    opening_svc = get_opening_service(session)
    await opening_svc.enrich_game_positions(positions)


def process_game(session: Session, game_id: int) -> GameInsightsPayload:
    """
    Synchronous full pipeline. Mutates session; caller should commit.
  Sets game.insights_status / insights_json / opening_name on success.
    """
    game = session.execute(select(Game).where(Game.id == game_id)).scalars().first()
    if game is None:
        raise ValueError("Game not found")

    game.insights_status = "processing"
    game.insights_error = None
    session.flush()

    try:
        _run_stockfish(session, game_id)
        session.flush()

        compute_move_quality_tags_for_game(session, game_id)
        session.flush()

        positions = get_game_positions_with_analysis(session, game_id)
        gp_ids = [p["game_position_id"] for p in positions]
        tags_by_gp = get_mistake_tags_for_game_positions(session, gp_ids)

        motifs_raw = enrich_tactical_motifs(session, positions, tags_by_gp)

        asyncio.run(_enrich_opening(session, positions))

        opening = build_opening_variation(positions, pgn_opening_name=game.opening_name)
        phases = compute_phases(positions)
        accuracy = compute_accuracy(positions, tags_by_gp)
        mistakes = _mistake_summary(tags_by_gp)

        if opening.get("name") and not game.opening_name:
            game.opening_name = opening["name"][:255]
        elif opening.get("name"):
            game.opening_name = opening["name"][:255]

        payload = GameInsightsPayload(
            opening=OpeningVariationInsight(**opening),
            phases=PhasesInsight(
                opening_end_move=int(phases["opening_end_move"]),
                endgame_start_move=phases.get("endgame_start_move"),
                segments=[PhaseSegment(**s) for s in phases.get("segments") or []],
            ),
            mistakes=MistakeSummaryInsight(**mistakes),
            accuracy=AccuracyInsight(**accuracy),
            tactical_motifs=TacticalMotifsInsight(
                top_motifs=[MotifCount(**m) for m in motifs_raw.get("top_motifs") or []],
                themed_move_count=int(motifs_raw.get("themed_move_count") or 0),
                highlights=[MotifHighlight(**h) for h in motifs_raw.get("highlights") or []],
            ),
        )
        game.insights_json = payload.model_dump_json()
        game.insights_status = "complete"
        game.insights_error = None
        session.flush()
        return payload
    except Exception as e:
        logger.exception("game_insights failed game_id=%s", game_id)
        game.insights_status = "failed"
        game.insights_error = str(e)[:500]
        session.flush()
        raise


def load_insights(game: Game) -> GameInsightsPayload | None:
    if not game.insights_json:
        return None
    try:
        return GameInsightsPayload.model_validate_json(game.insights_json)
    except Exception:
        return None


def annotate_positions_with_phase(
    positions: list[dict[str, Any]],
    insights: GameInsightsPayload | None,
) -> None:
    if insights is None:
        for p in positions:
            p["phase"] = None
        return
    phases_dict = insights.phases.model_dump()
    for p in positions:
        ply = int(p.get("ply_number") or 0)
        p["phase"] = phase_at_ply(phases_dict, ply)
        p["move_number"] = ply_to_move_number(ply)


def insights_summary_dict(insights: GameInsightsPayload) -> dict[str, Any]:
    return json.loads(insights.model_dump_json())
