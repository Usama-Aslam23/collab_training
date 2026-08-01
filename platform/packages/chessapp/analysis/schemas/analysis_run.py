from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel


class AnalysisRunStatusResponse(BaseModel):
    id: int
    imported_game_id: int
    status: str
    error: str | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None


class AnalysisRunDetailResponse(AnalysisRunStatusResponse):
    detail: dict | None = None

