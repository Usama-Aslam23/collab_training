from __future__ import annotations

import io
import re
from datetime import datetime, timezone

import chess.pgn
import httpx

from chessapp.games.config_legacy import lichess_api_base_url, lichess_token
from ..sync_filters import SyncFilters, lichess_perf_type_param
from .types import ExternalProfile, FetchedGame

_SITE_GAME_RE = re.compile(r"lichess\.org/([a-zA-Z0-9]{8,12})")


def _headers() -> dict[str, str]:
    h: dict[str, str] = {"Accept": "application/x-chess-pgn"}
    token = lichess_token()
    if token:
        h["Authorization"] = f"Bearer {token}"
    return h


async def fetch_lichess_profile(client: httpx.AsyncClient, username: str) -> ExternalProfile:
    url = f"{lichess_api_base_url().rstrip('/')}/api/user/{username}"
    res = await client.get(url, headers=_headers())
    if res.status_code == 404:
        raise ValueError(f"Lichess user '{username}' not found")
    res.raise_for_status()
    data = res.json()
    perfs = data.get("perfs") or {}
    rating = None
    for key in ("blitz", "rapid", "classical", "bullet"):
        if key in perfs and isinstance(perfs[key], dict):
            rating = perfs[key].get("rating")
            if rating is not None:
                break
    uname = data.get("username") or username
    return ExternalProfile(
        provider="lichess",
        username=uname,
        provider_user_id=data.get("id"),
        title=data.get("title"),
        rating=int(rating) if rating is not None else None,
        profile_url=f"https://lichess.org/@/{uname}",
    )


def _lichess_game_id_from_headers(headers: chess.pgn.Headers) -> str | None:
    site = headers.get("Site") or headers.get("Link") or ""
    m = _SITE_GAME_RE.search(site)
    return m.group(1) if m else None


def _parse_pgns(raw: str) -> list[tuple[str, chess.pgn.Headers]]:
    out: list[tuple[str, chess.pgn.Headers]] = []
    handle = io.StringIO(raw.strip())
    while True:
        game = chess.pgn.read_game(handle)
        if game is None:
            break
        buf = io.StringIO()
        print(game, file=buf, end="\n\n")
        out.append((buf.getvalue(), game.headers))
    return out


def _played_at_from_headers(headers: chess.pgn.Headers) -> datetime | None:
    utc = headers.get("UTCDate")
    utct = headers.get("UTCTime")
    if utc and utct and "?" not in utc:
        try:
            dt = datetime.strptime(f"{utc} {utct}", "%Y.%m.%d %H:%M:%S")
            return dt.replace(tzinfo=timezone.utc)
        except ValueError:
            pass
    date = headers.get("Date")
    if date and "?" not in date:
        try:
            dt = datetime.strptime(date.strip()[:10], "%Y.%m.%d")
            return dt.replace(tzinfo=timezone.utc)
        except ValueError:
            pass
    return None


def _time_class_from_headers(headers: chess.pgn.Headers) -> str | None:
    tc = (headers.get("TimeControl") or headers.get("Variant") or "").strip()
    event = (headers.get("Event") or "").lower()
    if "blitz" in event:
        return "blitz"
    if "rapid" in event:
        return "rapid"
    if "classical" in event:
        return "classical"
    if "correspondence" in event or "daily" in event:
        return "daily"
    if tc.startswith("-"):
        return "daily"
    return None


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


async def fetch_lichess_games(
    client: httpx.AsyncClient,
    username: str,
    *,
    filters: SyncFilters,
) -> list[FetchedGame]:
    params: dict[str, str | int] = {
        "max": filters.max_games,
        "moves": "true",
        "clocks": "false",
    }
    perf = lichess_perf_type_param(filters.time_classes)
    if perf:
        params["perfType"] = perf
    if filters.since:
        params["since"] = int(filters.since.timestamp() * 1000)
    if filters.until:
        params["until"] = int(filters.until.timestamp() * 1000)

    url = f"{lichess_api_base_url().rstrip('/')}/api/games/user/{username}"
    res = await client.get(url, params=params, headers=_headers())
    if res.status_code == 404:
        raise ValueError(f"Lichess user '{username}' not found")
    res.raise_for_status()
    raw = res.text
    if not raw.strip():
        return []

    games: list[FetchedGame] = []
    for pgn_text, headers in _parse_pgns(raw):
        gid = _lichess_game_id_from_headers(headers)
        if not gid:
            continue
        played_at = _played_at_from_headers(headers)
        if not _in_date_range(played_at, filters):
            continue
        games.append(
            FetchedGame(
                source_game_id=gid,
                pgn=pgn_text,
                played_at=played_at,
                time_class=_time_class_from_headers(headers),
                time_control=(headers.get("TimeControl") or "")[:64] or None,
            )
        )
    return games[: filters.max_games]
