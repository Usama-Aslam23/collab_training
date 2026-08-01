from __future__ import annotations

import chess
from fastapi import APIRouter, HTTPException

from chessapp.analysis.core.config import settings
from chessapp.analysis.schemas.theme import ThemePredictRequest, ThemePredictResponse
from chessapp.analysis.services.chessgrammar_client import ChessGrammarError, extract_tactics_from_fen
from chessapp.analysis.services.game_theme_integration import _map_chessgrammar_tactics

router = APIRouter(prefix="/api/analysis/themes", tags=["analysis"])


@router.post("/predict", response_model=ThemePredictResponse)
def predict_themes(body: ThemePredictRequest) -> ThemePredictResponse:
    """Predict tactical motifs for a FEN via ChessGrammar POST /extract."""
    fen = body.fen
    try:
        chess.Board(fen)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Invalid FEN: {e}") from e

    try:
        raw = extract_tactics_from_fen(
            base_url=settings.CHESSGRAMMAR_BASE_URL,
            fen=fen,
            patterns=settings.chessgrammar_patterns(),
            depth=settings.CHESSGRAMMAR_DEPTH,
            with_sequence=settings.CHESSGRAMMAR_WITH_SEQUENCE,
            api_key=settings.CHESSGRAMMAR_API_KEY,
        )
    except ChessGrammarError as e:
        raise HTTPException(status_code=502, detail=str(e)) from e

    mapped = _map_chessgrammar_tactics(raw)
    min_conf = settings.CHESSGRAMMAR_MIN_CONFIDENCE
    motifs = [
        {
            "label": m["motif"],
            "probability": m["confidence"],
            "threshold": min_conf,
        }
        for m in mapped
    ]
    return ThemePredictResponse(fen=fen, motifs=motifs)
