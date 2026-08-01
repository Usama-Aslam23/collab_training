"""
Imported-game analysis pipeline (single ownership model).

Three layers — do not mix them in one call chain:

1. **Ingest** — PGN → analysis ``Game`` + positions. Never runs Stockfish.
2. **Execute** — ``run_analysis_sync(analysis_game_id)`` → ``process_game``. The only
   Stockfish entry point for batch workers and for "wait until done" flows.
3. **Schedule** (optional) — ``process_game_background`` in ``game_insights.tasks``.
   API / interactive import only (``AUTO_ANALYZE_ON_IMPORT``). Never used from the
   v2 batch worker or from ``analyze_imported_game``.

The v2 worker calls ``analyze_imported_game`` only. That keeps one process, one pool,
and one execution path per game.
"""

from __future__ import annotations

import asyncio

from chessapp.games.services.analysis_run_service import prepare_analysis_run, resolve_analysis_game_id
from chessapp.games.services.chessapp_client import ChessappClientError
from chessapp.games.services.imported_game_snapshot import (
    apply_analysis_result,
    insights_complete,
    load_imported_game,
)
from chessapp.games.models import ImportedGame
from chessapp.games.services.pgn_metadata import metadata_from_pgn
from chessapp.shared.database import SessionLocal
from chessapp.shared.users import resolve_user_id


def refresh_opening_name_from_pgn(game: ImportedGame) -> str | None:
    """Prefer Chess.com ECOUrl / PGN Opening header over stale cached labels."""
    raw = (game.raw_pgn or "").strip()
    if not raw:
        return (game.opening_name or "").strip() or None
    try:
        parsed = metadata_from_pgn(raw).get("opening_name")
    except ValueError:
        parsed = None
    name = (parsed or game.opening_name or "").strip() or None
    if name:
        game.opening_name = name[:255]
    return name


def _sync_analysis_game_opening_name(analysis_id: int, opening_name: str | None) -> None:
    if not analysis_id or not opening_name:
        return
    from chessapp.analysis.db.database import SessionLocal as AnalysisSessionLocal
    from chessapp.analysis.models.game import Game as AnalysisGame

    adb = AnalysisSessionLocal()
    try:
        ag = adb.get(AnalysisGame, int(analysis_id))
        if ag is None:
            return
        ag.opening_name = opening_name[:255]
        adb.commit()
    finally:
        adb.close()


async def link_imported_game_to_analysis(
    *,
    client_id: str,
    imported_game_id: int,
    rerun: bool,
) -> int:
    """
    Ensure ``imported_games.analysis_game_id`` exists (ingest only).
    Returns analysis game id.
    """
    cid = client_id.strip()
    db = SessionLocal()
    try:
        game = load_imported_game(db, cid, imported_game_id)
        if game is None:
            raise ValueError("Game not found")
        if game.user_id is None:
            game.user_id = resolve_user_id(db, game.client_id)
        refresh_opening_name_from_pgn(game)
        prepare_analysis_run(db, game, rerun=rerun)
        db.commit()
        db.refresh(game)
        from chessapp.analysis.models.analysis_run import AnalysisRun

        run = db.get(AnalysisRun, int(game.analysis_run_id)) if game.analysis_run_id else None
        analysis_id = resolve_analysis_game_id(game, run)
        if analysis_id:
            _sync_analysis_game_opening_name(int(analysis_id), (game.opening_name or "").strip() or None)
            db.commit()
            return int(analysis_id)

        raw_pgn = game.raw_pgn
        user_id = int(game.user_id)
        source = game.source or "opening_trainer"
        source_game_id = game.source_game_id
        imported_opening_name = (game.opening_name or "").strip() or None
        db.commit()
    finally:
        db.close()

    from chessapp.games.services.analysis_inprocess import import_pgn

    try:
        result = await import_pgn(
            raw_pgn,
            user_id=user_id,
            source=source,
            source_game_id=source_game_id,
            opening_name=imported_opening_name,
            auto_analyze=False,
        )
    except ChessappClientError as e:
        raise ValueError(str(e)) from e

    analysis_id = int(result["game_id"])
    db = SessionLocal()
    try:
        game = load_imported_game(db, cid, imported_game_id)
        if game is None:
            raise ValueError("Game not found")
        game.analysis_game_id = analysis_id
        if game.analysis_run_id:
            from chessapp.analysis.models.analysis_run import AnalysisRun

            run2 = db.get(AnalysisRun, int(game.analysis_run_id))
            if run2:
                run2.analysis_game_id = analysis_id
                run2.status = "processing"
        db.commit()
    finally:
        db.close()
    _sync_analysis_game_opening_name(analysis_id, imported_opening_name)
    return analysis_id


async def analyze_imported_game(
    client_id: str,
    imported_game_id: int,
    *,
    rerun: bool = False,
) -> dict:
    """
    Full sync pipeline for one imported game: ingest (if needed) → Stockfish → snapshot.
    """
    cid = client_id.strip()
    try:
        analysis_id = await link_imported_game_to_analysis(
            client_id=cid,
            imported_game_id=imported_game_id,
            rerun=rerun,
        )
    except ValueError:
        raise
    except Exception:
        raise

    db = SessionLocal()
    try:
        game = load_imported_game(db, cid, imported_game_id)
        if game is None:
            raise ValueError("Game not found")
        if game.analysis_game_id and int(game.analysis_game_id) != analysis_id:
            analysis_id = int(game.analysis_game_id)
    finally:
        db.close()

    from chessapp.games.services.analysis_inprocess import fetch_game_detail, run_analysis_sync

    try:
        detail = await fetch_game_detail(analysis_id, include_themes=False)
    except ChessappClientError:
        db = SessionLocal()
        try:
            game = load_imported_game(db, cid, imported_game_id)
            if game is None:
                raise ValueError("Game not found") from None
            game.analysis_game_id = None
            db.commit()
        finally:
            db.close()
        if not rerun:
            return await analyze_imported_game(cid, imported_game_id, rerun=True)
        raise ValueError("Analysis game not found on chessapp server") from None

    status = (detail.get("insights_status") or "").lower()
    if rerun or status in ("pending", "failed", "") or not insights_complete(detail):
        await asyncio.to_thread(run_analysis_sync, analysis_id)
        detail = await fetch_game_detail(analysis_id, include_themes=False)

    db = SessionLocal()
    try:
        game = load_imported_game(db, cid, imported_game_id)
        if game is None:
            raise ValueError("Game not found")
        apply_analysis_result(db, game, detail)
        from chessapp.analysis.models.analysis_run import AnalysisRun

        if game.analysis_run_id:
            run = db.get(AnalysisRun, int(game.analysis_run_id))
            if run:
                run.analysis_game_id = game.analysis_game_id
                run.status = "complete" if game.analysis_complete else "pending"
                run.error = None
        db.commit()
    finally:
        db.close()

    return detail

