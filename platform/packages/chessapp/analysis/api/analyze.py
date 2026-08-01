from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from chessapp.analysis.core.config import settings
from chessapp.analysis.db.database import get_db
from chessapp.analysis.schemas.analyze import (
    FenAnalyzeRequest,
    FenAnalyzeResponse,
    FenMultipvAnalyzeRequest,
    FenMultipvAnalyzeResponse,
    MultipvLineOut,
)
from chessapp.analysis.services.stockfish_analysis import analyze_fen, analyze_fen_multipv

router = APIRouter(prefix="/api/analysis", tags=["analysis"])


@router.post("/fen", response_model=FenAnalyzeResponse)
def analyze_fen_position(
    body: FenAnalyzeRequest,
    db: Session = Depends(get_db),
) -> FenAnalyzeResponse:
    """Run Stockfish on a single FEN (for interactive coach board)."""
    del db  # stateless; pool is global
    if not settings.STOCKFISH_PATH:
        raise HTTPException(status_code=503, detail="STOCKFISH_PATH is not configured")
    depth = body.depth if body.depth is not None else settings.ANALYSIS_DEPTH
    try:
        result = analyze_fen(body.fen.strip(), depth)
    except ValueError as e:
        raise HTTPException(status_code=503, detail=str(e)) from e
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e)) from e
    return FenAnalyzeResponse(
        eval_cp=result.get("eval_cp"),
        mate_score=result.get("mate_score"),
        best_move_uci=result.get("best_move_uci"),
        best_move_san=result.get("best_move_san"),
        depth=depth,
    )


@router.post("/fen/multipv", response_model=FenMultipvAnalyzeResponse)
def analyze_fen_multipv_position(
    body: FenMultipvAnalyzeRequest,
    db: Session = Depends(get_db),
) -> FenMultipvAnalyzeResponse:
    """Run Stockfish multipv on a single FEN (coach move verification)."""
    del db
    if not settings.STOCKFISH_PATH:
        raise HTTPException(status_code=503, detail="STOCKFISH_PATH is not configured")
    depth = body.depth if body.depth is not None else settings.ANALYSIS_DEPTH
    multipv = min(body.multipv, 5)
    try:
        lines = analyze_fen_multipv(
            body.fen.strip(),
            depth=depth,
            multipv=multipv,
        )
    except ValueError as e:
        raise HTTPException(status_code=503, detail=str(e)) from e
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e)) from e
    return FenMultipvAnalyzeResponse(
        fen=body.fen.strip(),
        depth=depth,
        multipv=multipv,
        lines=[MultipvLineOut(**row) for row in lines],
    )
