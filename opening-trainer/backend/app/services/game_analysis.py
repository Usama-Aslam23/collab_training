from __future__ import annotations

import asyncio
import os
import time

from sqlalchemy.orm import Session

from ..models import ImportedGame
from .chessapp_client import (
    ChessappClientError,
    fetch_game_detail,
    import_pgn,
    process_game,
)
from .intelligence_snapshot import build_snapshot, snapshot_to_json


def _insights_complete(detail: dict) -> bool:
    status = (detail.get("insights_status") or "").lower()
    if status == "complete":
        return True
    positions = detail.get("positions") or []
    if not positions:
        return False
    with_eval = sum(
        1
        for p in positions
        if p.get("eval_cp") is not None or p.get("mate_score") is not None
    )
    return with_eval == len(positions) and detail.get("insights") is not None


def _poll_timeout_seconds() -> float:
    return float(os.environ.get("ANALYSIS_WAIT_TIMEOUT_SECONDS", "600"))


def _poll_interval_seconds() -> float:
    return float(os.environ.get("ANALYSIS_POLL_INTERVAL_SECONDS", "4"))


async def _poll_until_insights_complete(analysis_id: int) -> dict:
    """Wait for chessapp insights pipeline after a background process was queued."""
    deadline = time.monotonic() + _poll_timeout_seconds()
    last: dict = {}
    while time.monotonic() < deadline:
        last = await fetch_game_detail(analysis_id, include_themes=False)
        status = (last.get("insights_status") or "").lower()
        if _insights_complete(last):
            return last
        if status == "failed":
            raise ValueError("Analysis failed on the analysis server")
        await asyncio.sleep(_poll_interval_seconds())
    raise ValueError(
        f"Analysis timed out after {int(_poll_timeout_seconds())}s waiting for Stockfish"
    )


async def ensure_chessapp_analysis(session: Session, game: ImportedGame, *, rerun: bool = False) -> dict:
    """
    Import into chessapp (with auto-analyze) and ensure full insights pipeline completed.
    """
    analysis_id = game.analysis_game_id

    if not analysis_id:
        try:
            result = await import_pgn(
                game.raw_pgn,
                source=game.source or "opening_trainer",
                source_game_id=game.source_game_id,
                auto_analyze=True,
            )
        except ChessappClientError as e:
            raise ValueError(str(e)) from e
        analysis_id = int(result["game_id"])
        game.analysis_game_id = analysis_id
        session.flush()

    try:
        detail = await fetch_game_detail(analysis_id, include_themes=False)
    except ChessappClientError:
        game.analysis_game_id = None
        session.flush()
        if not rerun:
            return await ensure_chessapp_analysis(session, game, rerun=True)
        raise ValueError("Analysis game not found on chessapp server") from None

    status = (detail.get("insights_status") or "").lower()
    if rerun or status in ("pending", "failed", "") or not _insights_complete(detail):
        try:
            if status != "processing":
                await process_game(analysis_id, background=True)
            detail = await _poll_until_insights_complete(analysis_id)
        except ChessappClientError as e:
            raise ValueError(str(e)) from e

    game.analysis_complete = _insights_complete(detail)
    if game.analysis_complete:
        if detail.get("insights"):
            opening = detail["insights"].get("opening") or {}
            name = opening.get("name")
            if name:
                game.opening_name = str(name)[:255]
            game.intelligence_snapshot = snapshot_to_json(build_snapshot(game, detail))
    session.flush()
    return detail


async def refresh_intelligence_snapshot(session: Session, game: ImportedGame) -> None:
    """Re-fetch chessapp analysis and refresh stored intelligence snapshot."""
    if not game.analysis_game_id:
        raise ValueError("Game has no analysis_game_id")
    detail = await fetch_game_detail(game.analysis_game_id, include_themes=False)
    game.analysis_complete = _insights_complete(detail)
    if detail.get("insights"):
        opening = detail["insights"].get("opening") or {}
        name = opening.get("name")
        if name:
            game.opening_name = str(name)[:255]
        game.intelligence_snapshot = snapshot_to_json(build_snapshot(game, detail))
    session.flush()
