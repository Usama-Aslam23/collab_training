"""Analysis run helpers: prepare runs, resolve internal analysis game ids."""

from __future__ import annotations

from sqlalchemy.orm import Session

from chessapp.games.models import ImportedGame
from chessapp.shared.users import resolve_user_id


def prepare_analysis_run(db: Session, game: ImportedGame, *, rerun: bool = False) -> int:
    """
    Ensure imported_game has an active analysis_run in processing state.
    On rerun, creates a new run row and points imported_game at it.
    """
    from chessapp.analysis.models.analysis_run import AnalysisRun

    if game.user_id is None:
        game.user_id = resolve_user_id(db, game.client_id)

    if rerun:
        run = AnalysisRun(
            imported_game_id=game.id,
            user_id=int(game.user_id),
            analysis_game_id=game.analysis_game_id,
            status="processing",
            error=None,
        )
        db.add(run)
        db.flush()
        game.analysis_run_id = run.id
        return int(run.id)

    if game.analysis_run_id:
        run = db.get(AnalysisRun, int(game.analysis_run_id))
        if run is not None:
            run.status = "processing"
            run.error = None
            if game.analysis_game_id and run.analysis_game_id is None:
                run.analysis_game_id = game.analysis_game_id
            db.flush()
            return int(run.id)

    run = AnalysisRun(
        imported_game_id=game.id,
        user_id=int(game.user_id),
        analysis_game_id=game.analysis_game_id,
        status="processing",
        error=None,
    )
    db.add(run)
    db.flush()
    game.analysis_run_id = run.id
    return int(run.id)


def prime_batch_runs(
    db: Session,
    client_id: str,
    game_ids: list[int],
    *,
    rerun: bool,
) -> dict[int, int]:
    """Create/update runs for a batch before workers start. Returns game_id -> run_id."""
    cid = client_id.strip()
    out: dict[int, int] = {}
    for gid in game_ids:
        game = db.get(ImportedGame, gid)
        if game is None or game.client_id != cid:
            continue
        out[gid] = prepare_analysis_run(db, game, rerun=rerun)
    return out


def resolve_analysis_game_id(game: ImportedGame, run=None) -> int | None:
    """Internal FK to analysis.games — not exposed on public game APIs."""
    if run is not None and run.analysis_game_id:
        return int(run.analysis_game_id)
    if game.analysis_game_id:
        return int(game.analysis_game_id)
    return None
