"""Unified settings for platform API."""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv
from pydantic_settings import BaseSettings, SettingsConfigDict

# .../platform/packages/chessapp/shared/config.py → platform root is parents[3]
_PLATFORM_ROOT = Path(__file__).resolve().parents[3]
load_dotenv(_PLATFORM_ROOT / ".env", override=False)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=str(_PLATFORM_ROOT / ".env"), extra="ignore")

    database_url: str = f"sqlite:///{_PLATFORM_ROOT / 'data' / 'platform.db'}"
    api_port: int = 8000
    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"

    stockfish_path: str | None = None
    stockfish_pool_size: int = 4
    stockfish_threads: int = 1
    analysis_depth: int = 20
    analysis_max_parallel: int = 2

    lichess_token: str | None = None
    lichess_api_base_url: str = "https://lichess.org"
    chesscom_api_base_url: str = "https://api.chess.com"
    external_api_timeout_seconds: float = 45.0

    chessapp_api_url: str = "http://127.0.0.1:8000"

    openai_api_key: str | None = None
    chat_model: str = "gpt-4o-mini"

    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    def is_sqlite(self) -> bool:
        return self.database_url.startswith("sqlite")

    def data_dir(self) -> Path:
        d = _PLATFORM_ROOT / "data"
        d.mkdir(parents=True, exist_ok=True)
        return d


@lru_cache
def settings() -> Settings:
    url = os.environ.get("DATABASE_URL", "").strip()
    kwargs: dict = {}
    if url:
        kwargs["database_url"] = url
    return Settings(**kwargs)
