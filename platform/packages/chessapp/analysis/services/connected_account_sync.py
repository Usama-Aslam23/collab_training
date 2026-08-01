from __future__ import annotations

from datetime import datetime, timezone

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from chessapp.analysis.core.config import settings
from chessapp.analysis.models.connected_account import ConnectedAccount
from chessapp.analysis.models.game import Game
from chessapp.analysis.services.external.chesscom import fetch_chesscom_games, fetch_chesscom_profile
from chessapp.analysis.services.external.lichess import fetch_lichess_games, fetch_lichess_profile
from chessapp.analysis.services.external.types import FetchedGame
from chessapp.analysis.services.pgn_ingestion import ingest_pgn

SOURCE_BY_PROVIDER = {
    "lichess": "lichess",
    "chesscom": "chesscom",
}


def _game_already_imported(
    session: Session, user_id: int, source: str, source_game_id: str
) -> bool:
    row = session.execute(
        select(Game.id).where(
            Game.user_id == user_id,
            Game.source == source,
            Game.source_game_id == source_game_id,
        )
    ).first()
    return row is not None


async def lookup_external_profile(provider: str, username: str):
    username = username.strip()
    if not username:
        raise ValueError("username required")
    provider = provider.lower()
    if provider not in SOURCE_BY_PROVIDER:
        raise ValueError("provider must be 'lichess' or 'chesscom'")
    timeout = httpx.Timeout(settings.EXTERNAL_API_TIMEOUT_SECONDS)
    async with httpx.AsyncClient(timeout=timeout) as client:
        if provider == "lichess":
            return await fetch_lichess_profile(client, username)
        return await fetch_chesscom_profile(client, username)


async def _fetch_games_for_account(
    account: ConnectedAccount,
    *,
    max_games: int,
) -> list[FetchedGame]:
    timeout = httpx.Timeout(settings.EXTERNAL_API_TIMEOUT_SECONDS)
    async with httpx.AsyncClient(timeout=timeout) as client:
        if account.provider == "lichess":
            since_ms = None
            if account.last_synced_at:
                since_ms = int(account.last_synced_at.timestamp() * 1000)
            return await fetch_lichess_games(
                client,
                account.provider_username,
                max_games=max_games,
                since_ms=since_ms,
            )
        since = account.last_synced_at
        return await fetch_chesscom_games(
            client,
            account.provider_username,
            max_games=max_games,
            since=since,
        )


async def sync_connected_account(
    session: Session,
    account: ConnectedAccount,
    *,
    max_games: int = 20,
) -> dict[str, int]:
    if account.provider not in SOURCE_BY_PROVIDER:
        raise ValueError(f"Unsupported provider: {account.provider}")

    source = SOURCE_BY_PROVIDER[account.provider]
    remote_games = await _fetch_games_for_account(account, max_games=max_games)

    imported = 0
    skipped = 0
    failed = 0

    for item in remote_games:
        if _game_already_imported(session, account.user_id, source, item.source_game_id):
            skipped += 1
            continue
        try:
            ingest_pgn(
                session=session,
                user_id=account.user_id,
                raw_pgn=item.pgn,
                source=source,
                source_game_id=item.source_game_id,
            )
            imported += 1
        except ValueError:
            failed += 1

    account.last_synced_at = datetime.now(timezone.utc)
    session.flush()

    return {
        "fetched": len(remote_games),
        "imported": imported,
        "skipped": skipped,
        "failed": failed,
    }
