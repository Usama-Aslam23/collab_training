"""HTTP client for the main chessapp analysis API (Stockfish + opening book)."""

from __future__ import annotations

import httpx

from ..config import chessapp_api_base_url, chessapp_user_id


class ChessappClientError(Exception):
    pass


def _base() -> str:
    return chessapp_api_base_url()


async def import_pgn(
    pgn: str,
    *,
    source: str,
    source_game_id: str | None = None,
    auto_analyze: bool = True,
) -> dict:
    payload = {
        "user_id": chessapp_user_id(),
        "source": source,
        "pgn": pgn,
        "auto_analyze": auto_analyze,
    }
    if source_game_id:
        payload["source_game_id"] = source_game_id
    async with httpx.AsyncClient(timeout=httpx.Timeout(120.0)) as client:
        res = await client.post(f"{_base()}/api/games/import", json=payload)
        if res.status_code >= 400:
            raise ChessappClientError(res.text or f"Import failed ({res.status_code})")
        return res.json()


async def process_game(game_id: int, *, background: bool = True) -> dict:
    """Queue or run full game insights pipeline on chessapp."""
    params = {"background": "true" if background else "false"}
    async with httpx.AsyncClient(timeout=httpx.Timeout(600.0)) as client:
        res = await client.post(
            f"{_base()}/api/games/{game_id}/process",
            params=params,
        )
        if res.status_code == 503:
            raise ChessappClientError(
                "Stockfish is not configured on the analysis server (STOCKFISH_PATH)."
            )
        if res.status_code >= 400:
            raise ChessappClientError(res.text or f"Process failed ({res.status_code})")
        return res.json()


async def analyze_game(game_id: int) -> dict:
    return await process_game(game_id, background=False)


async def fetch_game_detail(
    game_id: int,
    *,
    fast: bool = True,
    include_themes: bool = True,
) -> dict:
    """Fetch analyzed game. `fast` skips Lichess enrich; themes on by default."""
    params = {
        "enrich_opening": "false" if fast else "true",
        "include_themes": "true" if include_themes else "false",
    }
    async with httpx.AsyncClient(timeout=httpx.Timeout(120.0)) as client:
        res = await client.get(f"{_base()}/api/games/{game_id}", params=params)
        if res.status_code == 404:
            raise ChessappClientError("Analysis game not found on chessapp server")
        if res.status_code >= 400:
            raise ChessappClientError(res.text or f"Fetch failed ({res.status_code})")
        return res.json()
