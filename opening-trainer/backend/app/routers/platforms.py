from datetime import date

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import ImportedGame, PlatformAccount
from ..schemas import (
    AnalyzeBatchRequest,
    AnalyzeBatchResponse,
    AnalyzeBatchStatusResponse,
    ExternalProfileResponse,
    GameStockfishAnalysisResponse,
    ImportedGameDetail,
    ImportedGameListResponse,
    ImportedGameSummary,
    PlatformAccountCreate,
    PlatformAccountListResponse,
    PlatformAccountResponse,
    SyncGamesRequest,
    SyncGamesResponse,
)
from ..services.analysis_jobs import (
    batch_progress,
    clear_error,
    get_error,
    is_batch_running,
    is_running,
    run_analysis_job,
    run_batch_analysis_job_sync,
)
from ..config import analysis_max_parallel
from ..services.chessapp_client import ChessappClientError, fetch_game_detail
from ..services.intelligence_snapshot import snapshot_from_json
from ..services.platform_sync import lookup_profile, normalize_provider, sync_platform_account
from ..services.sync_filters import SyncFilters

router = APIRouter(prefix="/api/profile", tags=["platforms"])


@router.get("/platforms/lookup", response_model=ExternalProfileResponse)
async def platform_lookup(
    provider: str = Query(...),
    username: str = Query(...),
) -> ExternalProfileResponse:
    try:
        profile = await lookup_profile(provider, username)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"External API error: {e}") from e
    return ExternalProfileResponse(
        provider=profile.provider,
        username=profile.username,
        provider_user_id=profile.provider_user_id,
        title=profile.title,
        rating=profile.rating,
        profile_url=profile.profile_url,
    )


@router.get("/platforms", response_model=PlatformAccountListResponse)
def list_platform_accounts(
    client_id: str = Query(...),
    db: Session = Depends(get_db),
) -> PlatformAccountListResponse:
    rows = (
        db.execute(
            select(PlatformAccount)
            .where(PlatformAccount.client_id == client_id.strip())
            .order_by(PlatformAccount.created_at.desc())
        )
        .scalars()
        .all()
    )
    return PlatformAccountListResponse(
        accounts=[PlatformAccountResponse.model_validate(r) for r in rows]
    )


@router.post("/platforms", response_model=PlatformAccountResponse, status_code=201)
async def link_platform_account(
    body: PlatformAccountCreate,
    client_id: str = Query(...),
    db: Session = Depends(get_db),
) -> PlatformAccountResponse:
    cid = client_id.strip()
    if not cid:
        raise HTTPException(status_code=400, detail="client_id required")
    provider = normalize_provider(body.provider)
    if provider not in ("lichess", "chesscom"):
        raise HTTPException(status_code=400, detail="provider must be lichess or chesscom")
    username = body.username.strip()
    if not username:
        raise HTTPException(status_code=400, detail="username required")

    try:
        profile = await lookup_profile(provider, username)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"External API error: {e}") from e

    existing = db.execute(
        select(PlatformAccount).where(
            PlatformAccount.client_id == cid,
            PlatformAccount.provider == provider,
            PlatformAccount.provider_username == profile.username,
        )
    ).scalars().first()

    if existing:
        existing.is_active = True
        existing.provider_user_id = profile.provider_user_id
        existing.profile_url = profile.profile_url
        account = existing
    else:
        account = PlatformAccount(
            client_id=cid,
            provider=provider,
            provider_username=profile.username,
            provider_user_id=profile.provider_user_id,
            profile_url=profile.profile_url,
            is_active=True,
        )
        db.add(account)

    db.commit()
    db.refresh(account)
    return PlatformAccountResponse.model_validate(account)


@router.delete("/platforms/{account_id}", status_code=204)
def unlink_platform_account(
    account_id: int,
    client_id: str = Query(...),
    db: Session = Depends(get_db),
) -> None:
    account = db.execute(
        select(PlatformAccount).where(
            PlatformAccount.id == account_id,
            PlatformAccount.client_id == client_id.strip(),
        )
    ).scalars().first()
    if account is None:
        raise HTTPException(status_code=404, detail="Account not found")
    db.delete(account)
    db.commit()


@router.post("/platforms/{account_id}/sync", response_model=SyncGamesResponse)
async def sync_platform_games(
    account_id: int,
    body: SyncGamesRequest,
    background_tasks: BackgroundTasks,
    client_id: str = Query(...),
    db: Session = Depends(get_db),
) -> SyncGamesResponse:
    account = db.execute(
        select(PlatformAccount).where(
            PlatformAccount.id == account_id,
            PlatformAccount.client_id == client_id.strip(),
            PlatformAccount.is_active.is_(True),
        )
    ).scalars().first()
    if account is None:
        raise HTTPException(status_code=404, detail="Account not found")

    filters = SyncFilters.from_request(
        max_games=body.max_games,
        time_classes=body.time_classes,
        since_date=body.since_date,
        until_date=body.until_date,
        incremental=body.incremental,
        last_synced_at=account.last_synced_at,
    )
    try:
        stats = await sync_platform_account(db, account, filters)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Sync failed: {e}") from e

    db.commit()

    if body.analyze_after_sync and not is_batch_running(client_id.strip()):
        game_ids = _resolve_batch_game_ids(
            db,
            client_id,
            AnalyzeBatchRequest(limit=body.max_games, only_unanalyzed=True),
        )
        if game_ids:
            background_tasks.add_task(
                run_batch_analysis_job_sync,
                client_id.strip(),
                game_ids,
                rerun=False,
            )

    return SyncGamesResponse(account_id=account.id, **stats)


@router.get("/games", response_model=ImportedGameListResponse)
def list_imported_games(
    client_id: str = Query(...),
    limit: int = Query(50, ge=1, le=500),
    source: str | None = Query(None),
    time_class: str | None = Query(None, description="Comma-separated: blitz,rapid,daily"),
    since_date: date | None = Query(None),
    until_date: date | None = Query(None),
    db: Session = Depends(get_db),
) -> ImportedGameListResponse:
    from datetime import datetime, time, timezone

    stmt = select(ImportedGame).where(ImportedGame.client_id == client_id.strip())
    if source:
        stmt = stmt.where(ImportedGame.source == source.strip().lower())
    if time_class:
        classes = [c.strip().lower() for c in time_class.split(",") if c.strip()]
        if classes:
            stmt = stmt.where(ImportedGame.time_class.in_(classes))
    if since_date:
        since_dt = datetime.combine(since_date, time.min, tzinfo=timezone.utc)
        stmt = stmt.where(ImportedGame.played_at >= since_dt)
    if until_date:
        until_dt = datetime.combine(until_date, time.max.replace(microsecond=0), tzinfo=timezone.utc)
        stmt = stmt.where(ImportedGame.played_at <= until_dt)
    rows = (
        db.execute(
            stmt.order_by(
                ImportedGame.played_at.desc().nullslast(),
                ImportedGame.cached_at.desc().nullslast(),
                ImportedGame.created_at.desc(),
            ).limit(limit)
        )
        .scalars()
        .all()
    )
    summaries: list[ImportedGameSummary] = []
    for g in rows:
        summaries.append(
            ImportedGameSummary(
                id=g.id,
                source=g.source,
                source_game_id=g.source_game_id,
                white_player=g.white_player,
                black_player=g.black_player,
                result=g.result,
                opening_name=g.opening_name,
                time_class=g.time_class,
                time_control=g.time_control,
                played_at=g.played_at,
                analysis_game_id=g.analysis_game_id,
                analysis_complete=bool(g.analysis_complete),
                cached_at=g.cached_at or g.created_at,
                created_at=g.created_at,
            )
        )
    return ImportedGameListResponse(games=summaries)


def _load_imported_game(game_id: int, client_id: str, db: Session) -> ImportedGame:
    game = db.execute(
        select(ImportedGame).where(
            ImportedGame.id == game_id,
            ImportedGame.client_id == client_id.strip(),
        )
    ).scalars().first()
    if game is None:
        raise HTTPException(status_code=404, detail="Game not found")
    return game


def _analysis_complete(detail: dict | None) -> bool:
    if not detail:
        return False
    status = (detail.get("insights_status") or "").lower()
    if status == "complete" and detail.get("insights"):
        return True
    if status in ("processing", "pending"):
        return False
    positions = detail.get("positions") or []
    if not positions:
        return False
    with_eval = sum(
        1
        for p in positions
        if p.get("eval_cp") is not None or p.get("mate_score") is not None
    )
    return with_eval == len(positions) and detail.get("insights") is not None


@router.get("/games/{game_id}/analysis", response_model=GameStockfishAnalysisResponse)
async def get_imported_game_analysis(
    game_id: int,
    client_id: str = Query(...),
    db: Session = Depends(get_db),
) -> GameStockfishAnalysisResponse:
    cid = client_id.strip()
    if is_running(cid, game_id):
        return GameStockfishAnalysisResponse(
            status="running",
            detail=None,
            message="Stockfish analysis in progress…",
        )
    err = get_error(cid, game_id)
    if err:
        return GameStockfishAnalysisResponse(status="error", detail=None, message=err)

    game = _load_imported_game(game_id, client_id, db)
    if not game.analysis_game_id:
        return GameStockfishAnalysisResponse(status="pending", detail=None)
    try:
        detail = await fetch_game_detail(game.analysis_game_id)
    except ChessappClientError as e:
        return GameStockfishAnalysisResponse(status="error", detail=None, message=str(e))

    chess_status = (detail.get("insights_status") or "").lower()
    if chess_status in ("processing", "pending"):
        return GameStockfishAnalysisResponse(
            status="running",
            detail=detail,
            message="Game analysis in progress on the analysis server…",
        )

    if _analysis_complete(detail):
        return GameStockfishAnalysisResponse(status="ready", detail=detail)
    return GameStockfishAnalysisResponse(
        status="pending",
        detail=detail,
        message="Analysis incomplete. Run analysis again.",
    )


def _resolve_batch_game_ids(
    db: Session,
    client_id: str,
    body: AnalyzeBatchRequest,
) -> list[int]:
    cid = client_id.strip()
    if body.game_ids:
        stmt = select(ImportedGame.id).where(
            ImportedGame.client_id == cid,
            ImportedGame.id.in_(body.game_ids),
        )
        if body.only_unanalyzed and not body.rerun:
            stmt = stmt.where(
                or_(
                    ImportedGame.analysis_complete.is_(False),
                    ImportedGame.analysis_complete.is_(None),
                )
            )
        return list(db.execute(stmt).scalars().all())

    stmt = select(ImportedGame.id).where(ImportedGame.client_id == cid)
    if body.only_unanalyzed and not body.rerun:
        # Skip only games with a finished Stockfish pass (not merely imported to chessapp).
        stmt = stmt.where(
            or_(
                ImportedGame.analysis_complete.is_(False),
                ImportedGame.analysis_complete.is_(None),
            )
        )
    rows = db.execute(
        stmt.order_by(ImportedGame.played_at.desc().nullslast(), ImportedGame.created_at.desc()).limit(
            body.limit
        )
    ).scalars().all()
    return list(rows)


@router.get("/games/analysis-batch", response_model=AnalyzeBatchStatusResponse)
def get_batch_analysis_status(
    client_id: str = Query(...),
) -> AnalyzeBatchStatusResponse:
    prog = batch_progress(client_id)
    return AnalyzeBatchStatusResponse(**prog.to_dict())


@router.post("/games/analyze-batch", response_model=AnalyzeBatchResponse)
async def analyze_imported_games_batch(
    background_tasks: BackgroundTasks,
    body: AnalyzeBatchRequest,
    client_id: str = Query(...),
    db: Session = Depends(get_db),
) -> AnalyzeBatchResponse:
    cid = client_id.strip()
    if is_batch_running(cid):
        prog = batch_progress(cid)
        return AnalyzeBatchResponse(
            status="running",
            queued=prog.total - prog.completed - prog.failed,
            message="Batch analysis already in progress.",
        )

    game_ids = _resolve_batch_game_ids(db, cid, body)
    if not game_ids:
        return AnalyzeBatchResponse(
            status="idle",
            queued=0,
            message="No games to analyze (all may already be queued or analyzed).",
        )

    background_tasks.add_task(
        run_batch_analysis_job_sync,
        cid,
        game_ids,
        rerun=body.rerun,
    )
    n = analysis_max_parallel()
    return AnalyzeBatchResponse(
        status="running",
        queued=len(game_ids),
        message=f"Queued {len(game_ids)} game(s); Stockfish runs {n} at a time until all finish.",
    )


@router.post("/games/{game_id}/analyze", response_model=GameStockfishAnalysisResponse)
async def analyze_imported_game(
    game_id: int,
    background_tasks: BackgroundTasks,
    client_id: str = Query(...),
    rerun: bool = Query(False),
    db: Session = Depends(get_db),
) -> GameStockfishAnalysisResponse:
    _load_imported_game(game_id, client_id, db)
    cid = client_id.strip()
    clear_error(cid, game_id)
    if is_running(cid, game_id):
        return GameStockfishAnalysisResponse(
            status="running",
            detail=None,
            message="Analysis already in progress.",
        )
    background_tasks.add_task(run_analysis_job, cid, game_id, rerun=rerun)
    return GameStockfishAnalysisResponse(
        status="running",
        detail=None,
        message="Stockfish analysis started. Refresh automatically when complete.",
    )


@router.get("/games/{game_id}", response_model=ImportedGameDetail)
def get_imported_game(
    game_id: int,
    client_id: str = Query(...),
    db: Session = Depends(get_db),
) -> ImportedGameDetail:
    game = db.execute(
        select(ImportedGame).where(
            ImportedGame.id == game_id,
            ImportedGame.client_id == client_id.strip(),
        )
    ).scalars().first()
    if game is None:
        raise HTTPException(status_code=404, detail="Game not found")

    provider_username = None
    if game.platform_account_id:
        acct = db.get(PlatformAccount, game.platform_account_id)
        if acct:
            provider_username = acct.provider_username

    return ImportedGameDetail(
        id=game.id,
        source=game.source,
        source_game_id=game.source_game_id,
        white_player=game.white_player,
        black_player=game.black_player,
        result=game.result,
        opening_name=game.opening_name,
        time_class=game.time_class,
        time_control=game.time_control,
        played_at=game.played_at,
        analysis_game_id=game.analysis_game_id,
        analysis_complete=bool(game.analysis_complete),
        cached_at=game.cached_at,
        created_at=game.created_at,
        raw_pgn=game.raw_pgn,
        provider_username=provider_username,
        intelligence_snapshot=snapshot_from_json(game.intelligence_snapshot),
    )
