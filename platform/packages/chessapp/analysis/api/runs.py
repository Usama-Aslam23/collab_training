from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from chessapp.analysis.core.config import settings
from chessapp.analysis.db.database import get_db
from chessapp.analysis.models.analysis_run import AnalysisRun
from chessapp.analysis.schemas.analysis_run import AnalysisRunDetailResponse, AnalysisRunStatusResponse
from chessapp.analysis.schemas.game import GamePositionDetail
from chessapp.analysis.services.game_analysis_queries import (
    get_game_positions_with_analysis,
    get_mistake_tags_for_game_positions,
)
from chessapp.analysis.services.game_insights import annotate_positions_with_phase, load_insights
from chessapp.analysis.services.structure_enrichment import enrich_game_position_structures
from chessapp.games.services.chessapp_client import ChessappClientError, fetch_game_detail

router = APIRouter(prefix="/api/analysis/runs", tags=["analysis"])


@router.get("/{run_id}", response_model=AnalysisRunDetailResponse)
async def get_analysis_run(
    run_id: int,
    include_detail: bool = Query(True),
    db: Session = Depends(get_db),
) -> AnalysisRunDetailResponse:
    run = db.get(AnalysisRun, run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="Analysis run not found")

    detail = None
    if include_detail and run.analysis_game_id:
        try:
            detail = await fetch_game_detail(int(run.analysis_game_id))
        except ChessappClientError:
            # If the underlying analysis game is missing, degrade gracefully.
            detail = None

    return AnalysisRunDetailResponse(
        id=run.id,
        imported_game_id=run.imported_game_id,
        status=run.status,
        error=run.error,
        created_at=run.created_at,
        updated_at=run.updated_at,
        detail=detail,
    )


@router.get("/{run_id}/positions", response_model=list[GamePositionDetail])
def get_analysis_run_positions(
    run_id: int,
    enrich_structures: bool = True,
    db: Session = Depends(get_db),
) -> list[GamePositionDetail]:
    """Per-ply evals, tags, and optional pawn structures for a completed run."""
    run = db.get(AnalysisRun, run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="Analysis run not found")
    if not run.analysis_game_id:
        return []

    from chessapp.analysis.models.game import Game

    game = db.get(Game, int(run.analysis_game_id))
    if game is None:
        raise HTTPException(status_code=404, detail="Analysis game not found")

    positions = get_game_positions_with_analysis(db, int(run.analysis_game_id))
    gp_ids = [p["game_position_id"] for p in positions]
    tags_by_gp = get_mistake_tags_for_game_positions(db, gp_ids)
    for p in positions:
        tag = tags_by_gp.get(p["game_position_id"])
        p["tag_type"] = tag["tag_type"] if tag else None
        p["cp_loss"] = tag["cp_loss"] if tag else None
    if enrich_structures and settings.STRUCTURE_ENRICH_GAME_DETAIL:
        enrich_game_position_structures(positions)
    insights = load_insights(game)
    annotate_positions_with_phase(positions, insights)
    return [GamePositionDetail.model_validate(p) for p in positions]


@router.get("/{run_id}/status", response_model=AnalysisRunStatusResponse)
def get_analysis_run_status(
    run_id: int,
    db: Session = Depends(get_db),
) -> AnalysisRunStatusResponse:
    run = db.get(AnalysisRun, run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="Analysis run not found")
    return AnalysisRunStatusResponse(
        id=run.id,
        imported_game_id=run.imported_game_id,
        status=run.status,
        error=run.error,
        created_at=run.created_at,
        updated_at=run.updated_at,
    )

