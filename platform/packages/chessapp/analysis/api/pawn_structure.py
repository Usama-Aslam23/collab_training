"""Pawn structure classification (chess_structure package)."""

from __future__ import annotations

import chess
from fastapi import APIRouter, HTTPException, Query

from chessapp.analysis.schemas.pawn_structure import PawnStructureAnalyzeResponse
from chessapp.analysis.services.pawn_structure_service import analyze_pawn_structure

router = APIRouter(prefix="/api/analysis/structure", tags=["analysis"])


@router.get("/analyze", response_model=PawnStructureAnalyzeResponse)
def analyze_structure(
    position: str = Query(..., description="FEN string"),
    query: str | None = Query(
        None,
        description="Optional natural-language focus for structure RAG excerpts",
    ),
    top_n: int = Query(3, ge=1, le=5),
    min_confidence: float = Query(0.55, ge=0.0, le=1.0),
) -> PawnStructureAnalyzeResponse:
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
