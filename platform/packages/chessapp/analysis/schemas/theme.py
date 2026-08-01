from pydantic import BaseModel, Field


class ThemePredictRequest(BaseModel):
    fen: str = Field(..., description="FEN string for the position")


class MotifPrediction(BaseModel):
    label: str
    probability: float
    threshold: float


class ThemePredictResponse(BaseModel):
    fen: str
    motifs: list[MotifPrediction]

