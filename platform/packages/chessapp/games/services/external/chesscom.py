from __future__ import annotations

import re
from datetime import datetime, timezone

import httpx

from chessapp.games.config_legacy import chesscom_api_base_url
from ..sync_filters import SyncFilters, chesscom_allowed_time_classes
from .types import ExternalProfile, FetchedGame

_ARCHIVE_RE = re.compile(r"/games/(\d{4})/(\d{2})$")


async def fetch_chesscom_profile(client: httpx.AsyncClient, username: str) -> ExternalProfile:
    url = f"{chesscom_api_base_url().rstrip('/')}/pub/player/{username}"
    res = await client.get(url)
    if res.status_code == 404:
        raise ValueError(f"Chess.com user '{username}' not found")
    res.raise_for_status()
    data = res.json()
    uname = data.get("username") or username
    return ExternalProfile(
        provider="chesscom",
        username=uname,
        provider_user_id=str(data.get("player_id")) if data.get("player_id") else None,
        title=data.get("title"),
        rating=None,
        profile_url=data.get("url") or f"https://www.chess.com/member/{uname}",
    )


async def _list_archive_months(client: httpx.AsyncClient, username: str) -> list[tuple[int, int]]:
    url = f"{chesscom_api_base_url().rstrip('/')}/pub/player/{username}/games/archives"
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
    m = re.search(r"/game/(?:live/)?([0-9a-f-]{36})", url, re.I)
    if m:
        return m.group(1)
    m = re.search(r"/game/(?:live/)?(\d+)", url)
    return m.group(1) if m else None


def _in_date_range(played_at: datetime | None, filters: SyncFilters) -> bool:
    from chessapp.games.services.sync_filters import ensure_utc_aware

    if played_at is None:
        return True
    played_at = ensure_utc_aware(played_at)
    if filters.since and played_at < filters.since:
        return False
    if filters.until and played_at > filters.until:
        return False
    return True


async def fetch_chesscom_games(
    client: httpx.AsyncClient,
    username: str,
    *,
    filters: SyncFilters,
) -> list[FetchedGame]:
    allowed_tc = chesscom_allowed_time_classes(filters.time_classes)
    months = await _list_archive_months(client, username)
    if not months:
        return []

    if filters.since is not None:
        since_key = (filters.since.year, filters.since.month)
        months = [m for m in months if m >= since_key]
    if filters.until is not None:
        until_key = (filters.until.year, filters.until.month)
        months = [m for m in months if m <= until_key]
    months = list(reversed(months))

    fetched: list[FetchedGame] = []
    for year, month in months:
        if len(fetched) >= filters.max_games:
            break
        archive_url = (
            f"{chesscom_api_base_url().rstrip('/')}/pub/player/{username}/games/{year}/{month:02d}"
        )
        res = await client.get(archive_url)
        if res.status_code != 200:
            continue
        for g in reversed(res.json().get("games") or []):
            if len(fetched) >= filters.max_games:
                break
            tc = (g.get("time_class") or "").lower()
            if tc not in allowed_tc:
                continue
            end_ts = g.get("end_time")
            played_at = datetime.fromtimestamp(end_ts, tz=timezone.utc) if end_ts else None
            if not _in_date_range(played_at, filters):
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
                    time_class=tc or None,
                    time_control=(g.get("time_control") or "")[:64] or None,
                )
            )
    return fetched
