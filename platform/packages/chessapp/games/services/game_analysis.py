from __future__ import annotations

from sqlalchemy.orm import Session

from chessapp.games.models import ImportedGame
from chessapp.games.services.analysis_run_service import resolve_analysis_game_id
from chessapp.games.services.chessapp_client import ChessappClientError, fetch_game_detail
from chessapp.games.services.imported_game_snapshot import apply_analysis_result
from chessapp.shared.users import resolve_user_id


async def ensure_chessapp_analysis_by_id(
    client_id: str,
    imported_game_id: int,
    *,
    rerun: bool = False,
) -> dict:
    """Import → sync Stockfish → snapshot. See ``game_analysis_pipeline``."""
    from chessapp.games.services.game_analysis_pipeline import analyze_imported_game

    return await analyze_imported_game(client_id, imported_game_id, rerun=rerun)


async def ensure_chessapp_analysis(session: Session, game: ImportedGame, *, rerun: bool = False) -> dict:
    if game.user_id is None:
        game.user_id = resolve_user_id(session, game.client_id)
    session.commit()
    return await ensure_chessapp_analysis_by_id(game.client_id, game.id, rerun=rerun)


async def refresh_intelligence_snapshot(session: Session, game: ImportedGame) -> None:
    from chessapp.analysis.models.analysis_run import AnalysisRun

    run = None
    if game.analysis_run_id:
        run = session.get(AnalysisRun, int(game.analysis_run_id))
    analysis_id = resolve_analysis_game_id(game, run)
    if not analysis_id:
        raise ValueError("Game has no analysis run with a completed analysis")
    detail = await fetch_game_detail(analysis_id, include_themes=False)
    apply_analysis_result(session, game, detail)
    session.flush()
