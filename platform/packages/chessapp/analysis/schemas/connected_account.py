from datetime import datetime

from pydantic import BaseModel, Field


class ExternalProfileResponse(BaseModel):
    provider: str
    username: str
    provider_user_id: str | None
    title: str | None
    rating: int | None
    profile_url: str


class ConnectedAccountCreate(BaseModel):
    provider: str = Field(..., description="lichess or chesscom")
    username: str = Field(..., min_length=1, max_length=255)


class ConnectedAccountResponse(BaseModel):
    id: int
    user_id: int
    provider: str
    provider_username: str
    provider_user_id: str | None
    is_active: bool
    last_synced_at: datetime | None
    created_at: datetime

    model_config = {"from_attributes": True}


class ConnectedAccountListResponse(BaseModel):
    accounts: list[ConnectedAccountResponse]


class SyncGamesRequest(BaseModel):
    max_games: int = Field(20, ge=1, le=100)


class SyncGamesResponse(BaseModel):
    account_id: int
    fetched: int
    imported: int
    skipped: int
    failed: int
