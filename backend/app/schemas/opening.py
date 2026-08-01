"""Public opening-book shapes (provider-agnostic)."""

from pydantic import BaseModel, ConfigDict, Field


class OpeningNameInfo(BaseModel):
    name: str = ""
    eco: str = ""


class OpeningMoveInfo(BaseModel):
    uci: str
    san: str
    popularity: float = Field(ge=0.0, le=1.0, description="Share of games from this position.")
    winrate: float = Field(
        ge=0.0,
        le=1.0,
        description="Expected score for the side to move if this move is played (wins + 0.5 draws).",
    )


class OpeningInfo(BaseModel):
    """Normalized opening statistics for one position."""

    model_config = ConfigDict(populate_by_name=True)

    opening: OpeningNameInfo = Field(default_factory=OpeningNameInfo)
    moves: list[OpeningMoveInfo] = Field(default_factory=list)
    is_book: bool = Field(default=False, serialization_alias="isBook")
