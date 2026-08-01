from pydantic import BaseModel


class GameAnalysisResponse(BaseModel):
    game_id: int
    total_positions_seen: int
    analyses_created: int
    analyses_skipped: int
    depth: int
    message: str = "Analysis complete"
