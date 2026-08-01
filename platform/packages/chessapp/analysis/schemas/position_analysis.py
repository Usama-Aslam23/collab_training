from __future__ import annotations

from pydantic import BaseModel, Field

from chessapp.analysis.schemas.analyze import FenAnalyzeResponse
from chessapp.analysis.schemas.pawn_structure import PawnStructureAnalyzeResponse


class PositionAnalyzeRequest(BaseModel):
    fen: str
    depth: int | None = None
    include_structure: bool = True
    structure_query: str | None = None


class PositionAnalyzeResponse(BaseModel):
    fen: str
    engine: FenAnalyzeResponse | None = None
    structure: PawnStructureAnalyzeResponse | None = None
