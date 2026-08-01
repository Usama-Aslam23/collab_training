from __future__ import annotations

import re
from datetime import datetime, timezone

import httpx

from chessapp.analysis.core.config import settings
from chessapp.analysis.services.external.types import ExternalProfile, FetchedGame

_ARCHIVE_RE = re.compile(r"/games/(\d{4})/(\d{2})$")
_GAME_UUID_RE = re.compile(r"/game/(?:live/)?([0-9a-f-]{36})", re.I)


async def fetch_chesscom_profile(client: httpx.AsyncClient, username: str) -> ExternalProfile:
    url = f"{settings.CHESSCOM_API_BASE_URL.rstrip('/')}/pub/player/{username}"
    res = await client.get(url)
    if res.status_code == 404:
        raise ValueError(f"Chess.com user '{username}' not found")
    res.raise_for_status()
    data = res.json()
    return ExternalProfile(
        provider="chesscom",
        username=data.get("username") or username,
        provider_user_id=str(data.get("player_id")) if data.get("player_id") else None,
        title=data.get("title"),
        rating=None,
        profile_url=data.get("url") or f"https://www.chess.com/member/{username}",
    )


async def _list_archive_months(client: httpx.AsyncClient, username: str) -> list[tuple[int, int]]:
    url = f"{settings.CHESSCOM_API_BASE_URL.rstrip('/')}/pub/player/{username}/games/archives"
    res = await client.get(url)
    if res.status_code == 404:
        raise ValueError(f"Chess.com user '{username}' not found")
    res.raise_for_status()
    archives = res.json().get("archives") or []
    months: list[tuple[int, int]] = []
    for entry in archives:
        m = _ARCHIVE_RE.search(entry)
        if m:
            months.append((int(m.group(1)), int(m.group(2))))
    return sorted(months)


def _game_id(g: dict) -> str | None:
    uid = g.get("uuid")
    if uid:
        return str(uid)
    url = g.get("url") or ""
    m = _GAME_UUID_RE.search(url)
    if m:
        return m.group(1)
    # Live game URLs: .../game/live/168777375018
    m = re.search(r"/game/(?:live/)?(\d+)", url)
    return m.group(1) if m else None


async def fetch_chesscom_games(
    client: httpx.AsyncClient,
    username: str,
    *,
    max_games: int = 20,
    since: datetime | None = None,
) -> list[FetchedGame]:
    months = await _list_archive_months(client, username)
    if not months:
        return []

    if since is not None:
        since_key = (since.year, since.month)
        months = [m for m in months if m >= since_key]
    months = list(reversed(months))

    fetched: list[FetchedGame] = []
    for year, month in months:
        if len(fetched) >= max_games:
            break
        archive_url = (
            f"{settings.CHESSCOM_API_BASE_URL.rstrip('/')}/pub/player/{username}/games/{year}/{month:02d}"
        )
        res = await client.get(archive_url)
        if res.status_code != 200:
            continue
        games_json = res.json().get("games") or []
        for g in reversed(games_json):
            if len(fetched) >= max_games:
                break
            end_ts = g.get("end_time")
            played_at = (
                datetime.fromtimestamp(end_ts, tz=timezone.utc) if end_ts else None
            )
            if since is not None and played_at is not None and played_at <= since:
                continue
            game_id = _game_id(g)
            pgn = (g.get("pgn") or "").strip()
            if not game_id or not pgn:
                continue
            fetched.append(
                FetchedGame(
                    source_game_id=game_id,
                    pgn=pgn,
                    played_at=played_at,
                )
            )
    return fetched
