from pydantic import BaseModel


class MoveQualityTagResponse(BaseModel):
    game_id: int
    positions_evaluated: int
    tags_created: int
    tags_skipped: int
    message: str
