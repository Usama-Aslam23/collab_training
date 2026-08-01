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

from chessapp.analysis.core.config import settings
from chessapp.analysis.db.database import SessionLocal
from chessapp.analysis.models.game import Game
from chessapp.analysis.models.game_position import GamePosition
from chessapp.analysis.schemas.game_insights import (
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
from chessapp.analysis.services.game_analysis_queries import (
    get_game_positions_with_analysis,
    get_mistake_tags_for_game_positions,
)
from chessapp.analysis.services.game_insights.accuracy import compute_accuracy
from chessapp.analysis.services.game_insights.motifs import enrich_tactical_motifs
from chessapp.analysis.services.game_insights.opening import build_opening_variation
from chessapp.analysis.services.game_insights.move_numbers import ply_to_move_number
from chessapp.analysis.services.game_insights.phases import compute_phases, eval_cp_at_opening_end, phase_at_ply
from chessapp.analysis.services.move_quality import compute_move_quality_tags_for_game
from chessapp.analysis.services.opening import get_opening_service
from chessapp.analysis.services.opening.opening_tree import classify_opening_from_tree
from chessapp.analysis.services.stockfish_analysis import analyze_positions_parallel
from chessapp.analysis.services.structure_enrichment import enrich_game_position_structures
from chessapp.insights.opening_identity import finalize_opening_insight

logger = logging.getLogger(__name__)


def _safe_flush(session: Session) -> None:
    from chessapp.shared.sqlite_lock import is_sqlite_database, sqlite_retry, sqlite_write_lock

    if is_sqlite_database():

        def _do() -> None:
            with sqlite_write_lock():
                session.flush()

        sqlite_retry(_do, session=session)
    else:
        session.flush()


def _safe_commit(session: Session) -> None:
    from chessapp.shared.sqlite_lock import is_sqlite_database, sqlite_retry, sqlite_write_lock

    if is_sqlite_database():

        def _do() -> None:
            with sqlite_write_lock():
                session.commit()

        sqlite_retry(_do, session=session)
    else:
        session.commit()


def _write_insights_status(game_id: int, status: str, error: str | None = None) -> None:
    """Dedicated short session for status updates (SQLite-safe)."""
    from chessapp.shared.sqlite_lock import is_sqlite_database, sqlite_retry, sqlite_write_lock

    def _do() -> None:
        db = SessionLocal()
        try:
            game = db.get(Game, game_id)
            if game is None:
                raise ValueError("Game not found")
            game.insights_status = status
            game.insights_error = error
            if is_sqlite_database():
                with sqlite_write_lock():
                    db.commit()
            else:
                db.commit()
        finally:
            db.close()

    if is_sqlite_database():
        sqlite_retry(_do)
    else:
        _do()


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


def _stockfish_pending_count(session: Session, game_id: int) -> int:
    """Positions still missing engine analysis at the configured depth."""
    if not settings.STOCKFISH_PATH:
        return 0
    from chessapp.analysis.services.stockfish_analysis import _existing_analysis

    depth = settings.ANALYSIS_DEPTH
    stmt = (
        select(GamePosition)
        .where(GamePosition.game_id == game_id)
        .options(joinedload(GamePosition.position))
    )
    missing = 0
    for gp in session.execute(stmt).scalars().unique().all():
        if gp.position is None:
            continue
        if not _existing_analysis(session, int(gp.position.id), depth):
            missing += 1
    return missing


def _run_stockfish(session: Session, game_id: int) -> None:
    if not settings.STOCKFISH_PATH:
        raise ValueError("STOCKFISH_PATH is not configured")
    if _stockfish_pending_count(session, game_id) == 0:
        return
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


async def _enrich_opening_for_insights(session: Session, positions: list[dict[str, Any]]) -> None:
    if not settings.OPENING_ENRICH_INSIGHTS:
        return
    opening_svc = get_opening_service(session)
    await opening_svc.enrich_opening_for_insights(positions)


async def _resolve_opening_label(
    session: Session,
    game: Game,
    positions: list[dict[str, Any]],
    opening: dict[str, Any],
) -> dict[str, Any]:
    """Fill opening name/eco from synced metadata or one line query when still empty."""
    out = dict(opening)
    if (out.get("name") or "").strip():
        return out
    fallback = (game.opening_name or "").strip()
    if fallback:
        out["name"] = fallback
        return out
    uci_moves: list[str] = []
    for p in positions:
        ply = int(p.get("ply_number") or 0)
        if ply <= 0 or ply > settings.OPENING_MAX_PLY_NUMBER:
            continue
        uci = (p.get("move_uci") or "").strip()
        if uci:
            uci_moves.append(uci)
    if not uci_moves:
        return out
    info = await get_opening_service(session).get_opening_data(",".join(uci_moves))
    if info.opening.name:
        out["name"] = info.opening.name
        if info.opening.eco:
            out["eco"] = info.opening.eco
    return out


def _finalize_opening_for_game(
    game: Game,
    positions: list[dict[str, Any]],
    opening: dict[str, Any],
) -> dict[str, Any]:
    return finalize_opening_insight(
        opening,
        pgn_name=game.opening_name,
        positions=positions,
    )


def _build_opening_insights_sync(
    session: Session,
    game: Game,
    positions: list[dict[str, Any]],
) -> dict[str, Any]:
    """Sync opening insights (safe from batch worker threads)."""
    tree_opening = classify_opening_from_tree(
        positions, pgn_opening_name=game.opening_name
    )
    if (tree_opening.get("name") or "").strip():
        opening = tree_opening
        explorer_opening = build_opening_variation(
            positions, pgn_opening_name=game.opening_name
        )
        if explorer_opening.get("book_exit_move") is not None:
            opening["book_exit_move"] = explorer_opening["book_exit_move"]
            opening["book_exit_san"] = explorer_opening.get("book_exit_san")
            opening["book_exit_class"] = explorer_opening.get("book_exit_class")
        if not opening.get("eco") and explorer_opening.get("eco"):
            opening["eco"] = explorer_opening["eco"]
        if explorer_opening.get("catalog_uci") and not opening.get("catalog_uci"):
            opening["catalog_uci"] = explorer_opening["catalog_uci"]
        return _finalize_opening_for_game(game, positions, opening)
    opening = build_opening_variation(positions, pgn_opening_name=game.opening_name)
    if not settings.OPENING_ENRICH_INSIGHTS:
        return _finalize_opening_for_game(game, positions, opening)
    opening = asyncio.run(_resolve_opening_label(session, game, positions, opening))
    return _finalize_opening_for_game(game, positions, opening)


async def _build_opening_insights(
    session: Session,
    game: Game,
    positions: list[dict[str, Any]],
) -> dict[str, Any]:
    if not settings.OPENING_ENRICH_INSIGHTS:
        return _build_opening_insights_sync(session, game, positions)
    tree_opening = classify_opening_from_tree(
        positions, pgn_opening_name=game.opening_name
    )
    if (tree_opening.get("name") or "").strip():
        opening = tree_opening
        explorer_opening = build_opening_variation(
            positions, pgn_opening_name=game.opening_name
        )
        if explorer_opening.get("book_exit_move") is not None:
            opening["book_exit_move"] = explorer_opening["book_exit_move"]
            opening["book_exit_san"] = explorer_opening.get("book_exit_san")
            opening["book_exit_class"] = explorer_opening.get("book_exit_class")
        if not opening.get("eco") and explorer_opening.get("eco"):
            opening["eco"] = explorer_opening["eco"]
        if explorer_opening.get("catalog_uci") and not opening.get("catalog_uci"):
            opening["catalog_uci"] = explorer_opening["catalog_uci"]
        return _finalize_opening_for_game(game, positions, opening)
    opening = build_opening_variation(positions, pgn_opening_name=game.opening_name)
    opening = await _resolve_opening_label(session, game, positions, opening)
    return _finalize_opening_for_game(game, positions, opening)


def _build_payload(
    game: Game,
    positions: list[dict[str, Any]],
    tags_by_gp: dict[int, dict[str, Any]],
    motifs_raw: dict[str, Any],
    *,
    opening: dict[str, Any],
) -> GameInsightsPayload:
    phases = compute_phases(positions)
    accuracy = compute_accuracy(positions, tags_by_gp)
    mistakes = _mistake_summary(tags_by_gp)

    preferred_name = (opening.get("name") or "").strip()
    if preferred_name:
        game.opening_name = str(preferred_name)[:255]

    return GameInsightsPayload(
        opening=OpeningVariationInsight(**opening),
        phases=PhasesInsight(
            opening_end_move=int(phases["opening_end_move"]),
            middlegame_start_move=phases.get("middlegame_start_move"),
            endgame_start_move=phases.get("endgame_start_move"),
            opening_end_eval_cp=eval_cp_at_opening_end(
                positions, int(phases["opening_end_move"])
            ),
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


def _process_game_with_session(session: Session, game_id: int) -> GameInsightsPayload:
    game = session.execute(select(Game).where(Game.id == game_id)).scalars().first()
    if game is None:
        raise ValueError("Game not found")

    # Commit status in a short session so we do not hold a row lock on `games` during Stockfish.
    _write_insights_status(game_id, "processing", None)
    session.expire_all()

    try:
        _run_stockfish(session, game_id)
        session.commit()

        pending = _stockfish_pending_count(session, game_id)
        if pending > 0:
            raise RuntimeError(
                f"Stockfish incomplete: {pending} position(s) still missing evals"
            )

        game = session.get(Game, game_id)
        if game is None:
            raise ValueError("Game not found")

        compute_move_quality_tags_for_game(session, game_id)
        session.commit()

        positions = get_game_positions_with_analysis(session, game_id)
        gp_ids = [p["game_position_id"] for p in positions]
        tags_by_gp = get_mistake_tags_for_game_positions(session, gp_ids)

        motifs_raw = enrich_tactical_motifs(session, positions, tags_by_gp)

        if settings.OPENING_ENRICH_INSIGHTS:
            asyncio.run(_enrich_opening_for_insights(session, positions))
        if settings.STRUCTURE_ENRICH_GAME_DETAIL:
            enrich_game_position_structures(positions)

        opening = _build_opening_insights_sync(session, game, positions)
        payload = _build_payload(
            game, positions, tags_by_gp, motifs_raw, opening=opening
        )
        game.insights_json = payload.model_dump_json()
        game.insights_status = "complete"
        game.insights_error = None
        session.commit()
        return payload
    except Exception as e:
        logger.exception("game_insights failed game_id=%s", game_id)
        session.rollback()
        _write_insights_status(game_id, "failed", str(e)[:500])
        raise


def _process_game_sqlite(game_id: int) -> GameInsightsPayload:
    """
    SQLite: separate short DB sessions so Stockfish does not hold one transaction
    open while the API serves requests (avoids 'database is locked' / PendingRollback).
    """
    _write_insights_status(game_id, "processing", None)

    db = SessionLocal()
    try:
        _run_stockfish(db, game_id)
        _safe_commit(db)
        pending = _stockfish_pending_count(db, game_id)
        if pending > 0:
            raise RuntimeError(
                f"Stockfish incomplete: {pending} position(s) still missing evals"
            )
    except Exception as e:
        db.rollback()
        _write_insights_status(game_id, "failed", str(e)[:500])
        raise
    finally:
        db.close()

    db = SessionLocal()
    try:
        game = db.get(Game, game_id)
        if game is None:
            raise ValueError("Game not found")

        compute_move_quality_tags_for_game(db, game_id)
        _safe_commit(db)

        positions = get_game_positions_with_analysis(db, game_id)
        gp_ids = [p["game_position_id"] for p in positions]
        tags_by_gp = get_mistake_tags_for_game_positions(db, gp_ids)
        motifs_raw = enrich_tactical_motifs(db, positions, tags_by_gp)

        if settings.OPENING_ENRICH_INSIGHTS:
            asyncio.run(_enrich_opening_for_insights(db, positions))
        if settings.STRUCTURE_ENRICH_GAME_DETAIL:
            enrich_game_position_structures(positions)

        opening = _build_opening_insights_sync(db, game, positions)
        payload = _build_payload(game, positions, tags_by_gp, motifs_raw, opening=opening)
        game.insights_json = payload.model_dump_json()
        game.insights_status = "complete"
        game.insights_error = None
        _safe_commit(db)
        return payload
    except Exception as e:
        logger.exception("game_insights failed game_id=%s", game_id)
        db.rollback()
        _write_insights_status(game_id, "failed", str(e)[:500])
        raise
    finally:
        db.close()


def process_game(session: Session, game_id: int) -> GameInsightsPayload:
    """
    Synchronous full pipeline. Mutates session; caller should commit (Postgres).
    On SQLite uses isolated sessions internally; caller commit is a no-op if unchanged.
    """
    from chessapp.shared.sqlite_lock import is_sqlite_database

    if is_sqlite_database():
        return _process_game_sqlite(game_id)
    return _process_game_with_session(session, game_id)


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
