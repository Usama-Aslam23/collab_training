"""Persist chessapp analysis results onto imported_games rows."""

from __future__ import annotations

import json

from sqlalchemy import select
from sqlalchemy.orm import Session

from chessapp.games.models import ImportedGame
from chessapp.insights.snapshot_service import persist_game_snapshot


def insights_complete(detail: dict) -> bool:
    """True only when insights exist and every position has an engine eval or mate."""
    status = (detail.get("insights_status") or "").lower()
    if status in ("failed", "processing", "pending"):
        return False
    positions = detail.get("positions") or []
    if not positions or detail.get("insights") is None:
        return False
    with_eval = sum(
        1
        for p in positions
        if p.get("eval_cp") is not None or p.get("mate_score") is not None
    )
    return with_eval == len(positions)


def load_imported_game(db: Session, client_id: str, imported_game_id: int) -> ImportedGame | None:
    cid = client_id.strip()
    return db.execute(
        select(ImportedGame).where(
            ImportedGame.id == imported_game_id,
            ImportedGame.client_id == cid,
        )
    ).scalars().first()


def apply_analysis_result(session: Session, game: ImportedGame, detail: dict) -> None:
    game.analysis_complete = insights_complete(detail)
    if game.analysis_complete:
        _sync_opening_to_analysis_game(session, game, detail)
    if game.analysis_complete and detail.get("insights"):
        opening = detail["insights"].get("opening") or {}
        name = (opening.get("name") or game.opening_name or detail.get("opening_name") or "").strip()
        if name:
            game.opening_name = str(name)[:255]
    if game.analysis_complete:
        persist_game_snapshot(session, game, detail)


def _sync_opening_to_analysis_game(session: Session, game: ImportedGame, detail: dict) -> None:
    if not game.analysis_game_id or not detail.get("insights"):
        return
    from chessapp.analysis.models.game import Game as AnalysisGame

    ag = session.get(AnalysisGame, int(game.analysis_game_id))
    if ag is None or not ag.insights_json:
        return
    try:
        payload = json.loads(ag.insights_json)
    except json.JSONDecodeError:
        return
    payload["opening"] = detail["insights"].get("opening") or payload.get("opening")
    ag.insights_json = json.dumps(payload)
