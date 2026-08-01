from __future__ import annotations

import io
import re
from datetime import datetime, timezone

import chess.pgn
import httpx

from chessapp.analysis.core.config import settings
from chessapp.analysis.services.external.types import ExternalProfile, FetchedGame

_SITE_GAME_RE = re.compile(r"lichess\.org/([a-zA-Z0-9]{8,12})")


def _headers() -> dict[str, str]:
    h: dict[str, str] = {"Accept": "application/x-chess-pgn"}
    if settings.LICHESS_TOKEN:
        h["Authorization"] = f"Bearer {settings.LICHESS_TOKEN}"
    return h


async def fetch_lichess_profile(client: httpx.AsyncClient, username: str) -> ExternalProfile:
    url = f"{settings.LICHESS_API_BASE_URL.rstrip('/')}/api/user/{username}"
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
    return ExternalProfile(
        provider="lichess",
        username=data.get("username") or username,
        provider_user_id=data.get("id"),
        title=data.get("title"),
        rating=int(rating) if rating is not None else None,
        profile_url=f"https://lichess.org/@/{data.get('username') or username}",
    )


def _lichess_game_id_from_headers(headers: chess.pgn.Headers) -> str | None:
    site = headers.get("Site") or headers.get("Link") or ""
    m = _SITE_GAME_RE.search(site)
    if m:
        return m.group(1)
    return None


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


async def fetch_lichess_games(
    client: httpx.AsyncClient,
    username: str,
    *,
    max_games: int = 20,
    since_ms: int | None = None,
) -> list[FetchedGame]:
    params: dict[str, str | int] = {"max": max_games, "moves": "true", "clocks": "false"}
    if since_ms is not None:
        params["since"] = since_ms
    url = f"{settings.LICHESS_API_BASE_URL.rstrip('/')}/api/games/user/{username}"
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
        games.append(
            FetchedGame(
                source_game_id=gid,
                pgn=pgn_text,
                played_at=_played_at_from_headers(headers),
            )
        )
    return games
