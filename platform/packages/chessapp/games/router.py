from datetime import date

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from chessapp.shared.database import get_db
from chessapp.games.models import ImportedGame, PlatformAccount
from chessapp.games.schemas import (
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
from chessapp.games.services.analysis_queue_v2 import (
    active_job_status,
    client_has_active_v2_job,
    enqueue_imported_games,
    imported_game_in_active_v2_job,
)
from chessapp.games.services.analysis_run_service import (
    prepare_analysis_run,
    resolve_analysis_game_id,
)
from chessapp.games.services.analysis_detail import enrich_analysis_detail_for_user
from chessapp.games.services.chessapp_client import ChessappClientError, fetch_game_detail
from chessapp.insights.snapshot_service import load_snapshot
from chessapp.games.services.platform_sync import lookup_profile, normalize_provider, sync_platform_account
from chessapp.games.services.sync_filters import SyncFilters
from chessapp.shared.users import resolve_user_id
from chessapp.analysis.services.stockfish_pool import game_processing_max_parallel

router = APIRouter(tags=["games"])


def _imported_game_summary(game: ImportedGame) -> ImportedGameSummary:
    return ImportedGameSummary(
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
        analysis_run_id=game.analysis_run_id,
        analysis_complete=bool(game.analysis_complete),
        cached_at=game.cached_at or game.created_at,
        created_at=game.created_at,
    )


@router.get("/user-id")
def get_user_id_for_client(
    client_id: str = Query(..., min_length=1),
    db: Session = Depends(get_db),
) -> dict[str, int]:
    """Map study client_id → canonical users.id (for analysis / MCP)."""
    return {"user_id": resolve_user_id(db, client_id.strip())}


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

    resolve_user_id(db, cid)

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

    if body.analyze_after_sync:
        cid = client_id.strip()
        game_ids = _resolve_batch_game_ids(
            db,
            cid,
            AnalyzeBatchRequest(limit=body.max_games, only_unanalyzed=True),
        )
        game_ids = [
            gid
            for gid in game_ids
            if not imported_game_in_active_v2_job(
                db, client_id=cid, imported_game_id=gid
            )
        ]
        if game_ids:
            enqueue_imported_games(
                db,
                client_id=cid,
                imported_game_ids=game_ids,
                concurrency=game_processing_max_parallel(),
                rerun=False,
            )
            db.commit()

    return SyncGamesResponse(account_id=account.id, **stats)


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
    return ImportedGameListResponse(games=[_imported_game_summary(g) for g in rows])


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


async def get_imported_game_analysis(
    game_id: int,
    client_id: str = Query(...),
    db: Session = Depends(get_db),
) -> GameStockfishAnalysisResponse:
    cid = client_id.strip()
    game = _load_imported_game(game_id, client_id, db)
    run_id = game.analysis_run_id

    if imported_game_in_active_v2_job(db, client_id=cid, imported_game_id=game_id):
        return GameStockfishAnalysisResponse(
            status="running",
            analysis_run_id=run_id,
            detail=None,
            message="Stockfish analysis in progress (v2 queue)…",
        )

    run = None
    if game.analysis_run_id:
        try:
            from chessapp.analysis.models.analysis_run import AnalysisRun

            run = db.get(AnalysisRun, int(game.analysis_run_id))
        except Exception:
            run = None

    if run is not None:
        run_id = run.id
        if run.status in ("processing", "pending", "running"):
            return GameStockfishAnalysisResponse(
                status="running",
                analysis_run_id=run_id,
                detail=None,
                message="Game analysis in progress…",
            )
        if run.status in ("failed", "error"):
            return GameStockfishAnalysisResponse(
                status="error",
                analysis_run_id=run_id,
                detail=None,
                message=run.error or "Analysis failed",
            )

    analysis_id = resolve_analysis_game_id(game, run)
    if not analysis_id:
        return GameStockfishAnalysisResponse(
            status="pending",
            analysis_run_id=run_id,
            detail=None,
        )

    try:
        detail = await fetch_game_detail(analysis_id)
    except ChessappClientError as e:
        return GameStockfishAnalysisResponse(
            status="error",
            analysis_run_id=run_id,
            detail=None,
            message=str(e),
        )

    chess_status = (detail.get("insights_status") or "").lower()
    if chess_status in ("processing", "pending"):
        return GameStockfishAnalysisResponse(
            status="running",
            analysis_run_id=run_id,
            detail=detail,
            message="Game analysis in progress on the analysis server…",
        )

    detail = enrich_analysis_detail_for_user(detail, game, db)

    if _analysis_complete(detail):
        return GameStockfishAnalysisResponse(
            status="ready",
            analysis_run_id=run_id,
            detail=detail,
        )
    return GameStockfishAnalysisResponse(
        status="pending",
        analysis_run_id=run_id,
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


def get_batch_analysis_status(
    client_id: str = Query(...),
    db: Session = Depends(get_db),
) -> AnalyzeBatchStatusResponse:
    """Prefer v2 DB-backed job status; legacy in-memory batch is deprecated."""
    st = active_job_status(db, client_id=client_id.strip())
    if st is not None:
        return AnalyzeBatchStatusResponse(
            status=str(st.get("status") or "running"),
            total=int(st.get("total") or 0),
            completed=int(st.get("completed") or 0),
            failed=int(st.get("failed") or 0),
            current_game_ids=[int(x) for x in (st.get("running_game_ids") or [])],
            current_run_ids=[],
            errors=[],
        )
    return AnalyzeBatchStatusResponse(
        status="idle",
        total=0,
        completed=0,
        failed=0,
        current_game_ids=[],
        current_run_ids=[],
        errors=[],
    )


@router.post("/analysis-batch/reset")
def reset_batch_analysis(
    client_id: str = Query(...),
) -> dict:
    """No-op for v2 queue; kept for older clients that call reset before enqueue."""
    return {"ok": True, "status": "v2"}


async def analyze_imported_games_batch(
    body: AnalyzeBatchRequest,
    client_id: str = Query(...),
    db: Session = Depends(get_db),
) -> AnalyzeBatchResponse:
    cid = client_id.strip()
    if client_has_active_v2_job(db, client_id=cid):
        st = active_job_status(db, client_id=cid) or {}
        remaining = int(st.get("total") or 0) - int(st.get("completed") or 0) - int(st.get("failed") or 0)
        return AnalyzeBatchResponse(
            status="running",
            queued=max(0, remaining),
            job_id=int(st["job_id"]) if st.get("job_id") else None,
            message="Batch analysis already in progress (v2 queue).",
        )

    game_ids = _resolve_batch_game_ids(db, cid, body)
    if not game_ids:
        return AnalyzeBatchResponse(
            status="idle",
            queued=0,
            job_id=None,
            message="No games to analyze (all may already be queued or analyzed).",
        )

    job = enqueue_imported_games(
        db,
        client_id=cid,
        imported_game_ids=game_ids,
        concurrency=game_processing_max_parallel(),
        rerun=body.rerun,
    )
    db.commit()
    n = game_processing_max_parallel()
    job_id = int(job.id) if job is not None else None
    return AnalyzeBatchResponse(
        status="running",
        queued=len(game_ids),
        job_id=job_id,
        message=(
            f"Queued {len(game_ids)} game(s) on v2 worker (job {job_id}); "
            f"Stockfish runs up to {n} games at a time."
        ),
    )


async def analyze_imported_game(
    game_id: int,
    client_id: str = Query(...),
    rerun: bool = Query(False),
    db: Session = Depends(get_db),
) -> GameStockfishAnalysisResponse:
    game = _load_imported_game(game_id, client_id, db)
    cid = client_id.strip()
    if imported_game_in_active_v2_job(db, client_id=cid, imported_game_id=game_id):
        return GameStockfishAnalysisResponse(
            status="running",
            analysis_run_id=game.analysis_run_id,
            detail=None,
            message="Analysis already queued on v2 worker.",
        )
    run_id = prepare_analysis_run(db, game, rerun=rerun)
    job = enqueue_imported_games(
        db,
        client_id=cid,
        imported_game_ids=[game_id],
        concurrency=1,
        rerun=rerun,
    )
    db.commit()
    job_id = int(job.id) if job is not None else None
    return GameStockfishAnalysisResponse(
        status="running",
        analysis_run_id=run_id,
        analysis_job_id=job_id,
        detail=None,
        message=f"Queued for Stockfish on v2 worker (job {job_id}). Refresh when complete.",
    )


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

    base = _imported_game_summary(game)
    return ImportedGameDetail(
        **base.model_dump(exclude={"cached_at"}),
        cached_at=game.cached_at,
        raw_pgn=game.raw_pgn,
        provider_username=provider_username,
        intelligence_snapshot=load_snapshot(db, game),
    )


# Canonical game library: GET /api/games, GET /api/games/{id}, …
# Legacy (UI compat): GET /api/profile/games, …
games_library_router = APIRouter(tags=["games"])
games_library_legacy_router = APIRouter(prefix="/games", tags=["games"])


def _register_games_library(r: APIRouter) -> None:
    r.add_api_route(
        "",
        list_imported_games,
        methods=["GET"],
        response_model=ImportedGameListResponse,
    )
    r.add_api_route(
        "/analysis-batch",
        get_batch_analysis_status,
        methods=["GET"],
        response_model=AnalyzeBatchStatusResponse,
    )
    r.add_api_route(
        "/analyze-batch",
        analyze_imported_games_batch,
        methods=["POST"],
        response_model=AnalyzeBatchResponse,
    )
    r.add_api_route(
        "/{game_id}/analysis",
        get_imported_game_analysis,
        methods=["GET"],
        response_model=GameStockfishAnalysisResponse,
    )
    r.add_api_route(
        "/{game_id}/analyze",
        analyze_imported_game,
        methods=["POST"],
        response_model=GameStockfishAnalysisResponse,
    )
    r.add_api_route(
        "/{game_id}",
        get_imported_game,
        methods=["GET"],
        response_model=ImportedGameDetail,
    )


_register_games_library(games_library_router)
_register_games_library(games_library_legacy_router)
