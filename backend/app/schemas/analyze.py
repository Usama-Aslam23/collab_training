from pydantic import BaseModel, Field


class FenAnalyzeRequest(BaseModel):
    fen: str = Field(..., min_length=10)
    depth: int | None = Field(None, ge=1, le=30)


class FenAnalyzeResponse(BaseModel):
    eval_cp: int | None = None
    mate_score: int | None = None
    best_move_uci: str | None = None
    best_move_san: str | None = None
    depth: int


class FenMultipvAnalyzeRequest(BaseModel):
    fen: str = Field(..., min_length=10)
    depth: int | None = Field(None, ge=1, le=24)
    multipv: int = Field(3, ge=1, le=5)


class MultipvLineOut(BaseModel):
    rank: int
    move_uci: str
    move_san: str
    eval_cp: int | None = None
    mate_plies: int | None = None


class FenMultipvAnalyzeResponse(BaseModel):
    fen: str
    depth: int
    multipv: int
    lines: list[MultipvLineOut] = Field(default_factory=list)
