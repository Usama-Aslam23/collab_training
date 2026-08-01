"""Single-position analysis: Stockfish eval + pawn structures."""

from __future__ import annotations

import chess
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from chessapp.analysis.core.config import settings
from chessapp.analysis.db.database import get_db
from chessapp.analysis.schemas.analyze import FenAnalyzeRequest, FenAnalyzeResponse
from chessapp.analysis.schemas.pawn_structure import PawnStructureAnalyzeResponse
from chessapp.analysis.schemas.position_analysis import PositionAnalyzeRequest, PositionAnalyzeResponse
from chessapp.analysis.services.pawn_structure_service import analyze_pawn_structure
from chessapp.analysis.services.stockfish_analysis import analyze_fen

router = APIRouter(prefix="/api/analysis/positions", tags=["analysis"])


@router.post("", response_model=PositionAnalyzeResponse)
def analyze_position_endpoint(
    body: PositionAnalyzeRequest,
    db: Session = Depends(get_db),
) -> PositionAnalyzeResponse:
    del db
    fen = body.fen.strip()
    try:
        chess.Board(fen)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=f"invalid FEN: {e}") from e

    engine_out: FenAnalyzeResponse | None = None
    if settings.STOCKFISH_PATH:
        depth = body.depth if body.depth is not None else settings.ANALYSIS_DEPTH
        try:
            result = analyze_fen(fen, depth)
            engine_out = FenAnalyzeResponse(
                eval_cp=result.get("eval_cp"),
                mate_score=result.get("mate_score"),
                best_move_uci=result.get("best_move_uci"),
                best_move_san=result.get("best_move_san"),
                depth=depth,
            )
        except ValueError as e:
            raise HTTPException(status_code=503, detail=str(e)) from e

    structure_out: PawnStructureAnalyzeResponse | None = None
    if body.include_structure:
        try:
            payload = analyze_pawn_structure(fen, query=body.structure_query)
            structure_out = PawnStructureAnalyzeResponse(**payload)
        except Exception as e:
            raise HTTPException(status_code=500, detail=str(e)) from e

    return PositionAnalyzeResponse(fen=fen, engine=engine_out, structure=structure_out)


@router.post("/fen", response_model=FenAnalyzeResponse, include_in_schema=False)
def analyze_position_fen_alias(
    body: FenAnalyzeRequest,
    db: Session = Depends(get_db),
) -> FenAnalyzeResponse:
    """Backward-compatible alias for clients using POST .../positions/fen."""
    del db
    if not settings.STOCKFISH_PATH:
        raise HTTPException(status_code=503, detail="STOCKFISH_PATH is not configured")
    depth = body.depth if body.depth is not None else settings.ANALYSIS_DEPTH
    try:
        result = analyze_fen(body.fen.strip(), depth)
    except ValueError as e:
        raise HTTPException(status_code=503, detail=str(e)) from e
    return FenAnalyzeResponse(
        eval_cp=result.get("eval_cp"),
        mate_score=result.get("mate_score"),
        best_move_uci=result.get("best_move_uci"),
        best_move_san=result.get("best_move_san"),
        depth=depth,
    )


@router.get("/structure", response_model=PawnStructureAnalyzeResponse)
def analyze_position_structure(
    position: str = Query(..., description="FEN string"),
    query: str | None = Query(None),
    top_n: int = Query(3, ge=1, le=5),
    min_confidence: float = Query(0.55, ge=0.0, le=1.0),
) -> PawnStructureAnalyzeResponse:
    """Alias of GET /api/analysis/structure/analyze for position-scoped clients."""
    fen = position.strip()
    try:
        chess.Board(fen)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=f"invalid FEN: {e}") from e
    try:
        payload = analyze_pawn_structure(
            fen,
            query=query,
            top_n=top_n,
            min_confidence=min_confidence,
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e)) from e
    return PawnStructureAnalyzeResponse(**payload)
