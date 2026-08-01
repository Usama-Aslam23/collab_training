from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from chessapp.analysis.core.config import settings
from chessapp.analysis.db.database import get_db
from chessapp.analysis.models.game import Game
from chessapp.shared.models.user import User
from chessapp.analysis.schemas.game import (
    GameDetailResponse,
    GameListResponse,
    GamePositionDetail,
    GameSummary,
    PGNImportRequest,
    PGNImportResponse,
)
from chessapp.analysis.schemas.game_analysis import GameAnalysisResponse
from chessapp.analysis.schemas.move_quality import MoveQualityTagResponse
from chessapp.analysis.services.game_analysis_queries import (
    get_game_positions_with_analysis,
    get_mistake_tags_for_game_positions,
)
from chessapp.analysis.services.game_insights import (
    annotate_positions_with_phase,
    load_insights,
    process_game,
)
from chessapp.analysis.services.game_insights.tasks import process_game_background
from chessapp.analysis.services.position_themes import attach_themes_to_positions
from chessapp.analysis.services.opening import get_opening_service
from chessapp.analysis.services.structure_enrichment import enrich_game_position_structures
from chessapp.analysis.services.pgn_ingestion import ingest_pgn
from chessapp.analysis.services.move_quality import compute_move_quality_tags_for_game

router = APIRouter(prefix="/api/analysis/games", tags=["analysis"])


def _schedule_processing(background_tasks: BackgroundTasks, game_id: int) -> None:
    background_tasks.add_task(process_game_background, game_id)


def _build_game_detail(
    game: Game,
    positions: list[dict],
    *,
    include_themes: bool,
    enrich_opening: bool,
) -> GameDetailResponse:
    insights = load_insights(game)
    annotate_positions_with_phase(positions, insights)
    return GameDetailResponse(
        id=game.id,
        white_player=game.white_player,
        black_player=game.black_player,
        result=game.result,
        source=game.source,
        played_at=game.played_at,
        opening_name=game.opening_name,
        time_control=game.time_control,
        raw_pgn=game.raw_pgn,
        insights_status=game.insights_status,
        insights=insights,
        positions=[GamePositionDetail.model_validate(p) for p in positions],
    )


@router.post("/import", response_model=PGNImportResponse)
def import_pgn(
    body: PGNImportRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
):
    user = db.execute(select(User).where(User.id == body.user_id)).scalars().first()
    if user is None:
        raise HTTPException(status_code=404, detail="User not found")
    try:
        result = ingest_pgn(
            session=db,
            user_id=body.user_id,
            raw_pgn=body.pgn,
            source=body.source,
            source_game_id=body.source_game_id,
            opening_name=body.opening_name,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    game_id = result["game_id"]
    auto = body.auto_analyze and settings.AUTO_ANALYZE_ON_IMPORT
    if auto:
        if not settings.STOCKFISH_PATH:
            game = db.get(Game, game_id)
            if game:
                game.insights_status = "failed"
                game.insights_error = "STOCKFISH_PATH is not configured"
        else:
            _schedule_processing(background_tasks, game_id)

    db.commit()
    game = db.get(Game, game_id)
    status = game.insights_status if game else "pending"
    return PGNImportResponse(
        game_id=game_id,
        positions_created=result["positions_created"],
        game_positions_created=result["game_positions_created"],
        insights_status=status,
        message="PGN imported; analysis queued" if auto else "PGN imported successfully",
    )


@router.get("", response_model=GameListResponse)
def list_games(db: Session = Depends(get_db)):
    stmt = select(Game).order_by(Game.created_at.desc())
    games = [GameSummary.model_validate(g) for g in db.execute(stmt).scalars().all()]
    return GameListResponse(games=games)


@router.get(
    "/{game_id}",
    response_model=GameDetailResponse,
    response_model_by_alias=True,
)
async def get_game(
    game_id: int,
    enrich_opening: bool = False,
    enrich_structures: bool = True,
    include_themes: bool = True,
    db: Session = Depends(get_db),
):
    game = db.execute(select(Game).where(Game.id == game_id)).scalars().first()
    if game is None:
        raise HTTPException(status_code=404, detail="Game not found")
    positions = get_game_positions_with_analysis(db, game_id)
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
    if enrich_structures and settings.STRUCTURE_ENRICH_GAME_DETAIL:
        enrich_game_position_structures(positions)
    db.commit()
    return _build_game_detail(
        game,
        positions,
        include_themes=include_themes,
        enrich_opening=enrich_opening,
    )


@router.post("/{game_id}/process", response_model=GameAnalysisResponse)
def process_game_endpoint(
    game_id: int,
    background_tasks: BackgroundTasks,
    background: bool = True,
    db: Session = Depends(get_db),
):
    """Run full insights pipeline: Stockfish, mistakes, opening variation, phases, accuracy."""
    if not settings.STOCKFISH_PATH:
        raise HTTPException(status_code=503, detail="STOCKFISH_PATH is not configured")
    game = db.execute(select(Game).where(Game.id == game_id)).scalars().first()
    if game is None:
        raise HTTPException(status_code=404, detail="Game not found")

    if background:
        game.insights_status = "pending"
        db.commit()
        _schedule_processing(background_tasks, game_id)
        return GameAnalysisResponse(
            game_id=game_id,
            total_positions_seen=0,
            analyses_created=0,
            analyses_skipped=0,
            depth=settings.ANALYSIS_DEPTH,
            message="Game processing queued",
        )

    try:
        process_game(db, game_id)
        db.commit()
    except ValueError as e:
        raise HTTPException(status_code=503, detail=str(e)) from e
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=str(e)) from e

    return GameAnalysisResponse(
        game_id=game_id,
        total_positions_seen=0,
        analyses_created=0,
        analyses_skipped=0,
        depth=settings.ANALYSIS_DEPTH,
        message="Game processing complete",
    )


@router.post("/{game_id}/analyze", response_model=GameAnalysisResponse)
def analyze_game(
    game_id: int,
    background_tasks: BackgroundTasks,
    background: bool = True,
    db: Session = Depends(get_db),
):
    """Backward-compatible alias for ``POST /{game_id}/process``."""
    return process_game_endpoint(game_id, background_tasks, background=background, db=db)


@router.post("/{game_id}/tag-mistakes", response_model=MoveQualityTagResponse)
def tag_mistakes(game_id: int, db: Session = Depends(get_db)):
    game = db.execute(select(Game).where(Game.id == game_id)).scalars().first()
    if game is None:
        raise HTTPException(status_code=404, detail="Game not found")
    result = compute_move_quality_tags_for_game(db, game_id)
    db.commit()
    return MoveQualityTagResponse(
        game_id=result["game_id"],
        positions_evaluated=result["positions_evaluated"],
        tags_created=result["tags_created"],
        tags_skipped=result["tags_skipped"],
        message=result["message"],
    )
