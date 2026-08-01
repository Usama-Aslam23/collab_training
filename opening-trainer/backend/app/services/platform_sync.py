from __future__ import annotations

from datetime import datetime, timezone

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import external_api_timeout_seconds
from ..models import ImportedGame, PlatformAccount
from .external.chesscom import fetch_chesscom_games, fetch_chesscom_profile
from .external.lichess import fetch_lichess_games, fetch_lichess_profile
from .external.types import ExternalProfile, FetchedGame
from .pgn_metadata import metadata_from_pgn
from .sync_filters import SyncFilters

SOURCE_BY_PROVIDER = {"lichess": "lichess", "chesscom": "chesscom"}


def normalize_provider(provider: str) -> str:
    p = provider.lower().strip()
    if p in ("chess.com", "chess_com"):
        return "chesscom"
    return p


async def lookup_profile(provider: str, username: str) -> ExternalProfile:
    username = username.strip()
    if not username:
        raise ValueError("username required")
    provider = normalize_provider(provider)
    if provider not in SOURCE_BY_PROVIDER:
        raise ValueError("provider must be lichess or chesscom")
    timeout = httpx.Timeout(external_api_timeout_seconds())
    async with httpx.AsyncClient(timeout=timeout) as client:
        if provider == "lichess":
            return await fetch_lichess_profile(client, username)
        return await fetch_chesscom_profile(client, username)


def _get_cached(
    session: Session, client_id: str, source: str, source_game_id: str
) -> ImportedGame | None:
    return session.execute(
        select(ImportedGame).where(
            ImportedGame.client_id == client_id,
            ImportedGame.source == source,
            ImportedGame.source_game_id == source_game_id,
        )
    ).scalars().first()


async def _fetch_remote(account: PlatformAccount, filters: SyncFilters) -> list[FetchedGame]:
    timeout = httpx.Timeout(external_api_timeout_seconds())
    async with httpx.AsyncClient(timeout=timeout) as client:
        if account.provider == "lichess":
            return await fetch_lichess_games(client, account.provider_username, filters=filters)
        return await fetch_chesscom_games(client, account.provider_username, filters=filters)


def _insert_cached_game(
    session: Session,
    account: PlatformAccount,
    source: str,
    item: FetchedGame,
    meta: dict,
    played_at: datetime | None,
) -> None:
    now = datetime.now(timezone.utc)
    session.add(
        ImportedGame(
            client_id=account.client_id,
            platform_account_id=account.id,
            source=source,
            source_game_id=item.source_game_id,
            raw_pgn=item.pgn,
            white_player=str(meta["white_player"]),
            black_player=str(meta["black_player"]),
            result=str(meta["result"]),
            opening_name=meta["opening_name"] if isinstance(meta["opening_name"], str) else None,
            played_at=played_at if isinstance(played_at, datetime) else None,
            time_class=item.time_class,
            time_control=item.time_control,
            cached_at=now,
            updated_at=now,
        )
    )


async def sync_platform_account(
    session: Session,
    account: PlatformAccount,
    filters: SyncFilters,
) -> dict[str, int]:
    source = SOURCE_BY_PROVIDER.get(account.provider)
    if not source:
        raise ValueError(f"Unsupported provider: {account.provider}")

    remote = await _fetch_remote(account, filters)
    imported = cached = refreshed = failed = 0
    now = datetime.now(timezone.utc)

    for item in remote:
        existing = _get_cached(session, account.client_id, source, item.source_game_id)
        if existing:
            cached += 1
            # Keep played_at in sync with the platform API (fixes legacy timezone mistakes).
            if item.played_at and existing.played_at != item.played_at:
                existing.played_at = item.played_at
                existing.updated_at = now
                refreshed += 1
            continue
        try:
            meta = metadata_from_pgn(item.pgn)
            played_at = item.played_at or meta.get("played_at")
            _insert_cached_game(
                session,
                account,
                source,
                item,
                meta,
                played_at if isinstance(played_at, datetime) else None,
            )
            imported += 1
        except ValueError:
            failed += 1

    account.last_synced_at = now
    session.flush()
    return {
        "fetched": len(remote),
        "imported": imported,
        "cached": cached,
        "refreshed": refreshed,
        "failed": failed,
    }
