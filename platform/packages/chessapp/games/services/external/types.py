from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class ExternalProfile:
    provider: str
    username: str
    provider_user_id: str | None
    title: str | None
    rating: int | None
    profile_url: str


@dataclass(frozen=True)
class FetchedGame:
    source_game_id: str
    pgn: str
    played_at: datetime | None
    time_class: str | None = None
    time_control: str | None = None
