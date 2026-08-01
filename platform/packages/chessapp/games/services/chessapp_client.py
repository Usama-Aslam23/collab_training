"""Analysis client — in-process by default; HTTP fallback when CHESSAPP_USE_HTTP=1."""

from __future__ import annotations

import os

import httpx

from chessapp.games import config_legacy as cfg


class ChessappClientError(Exception):
    pass


def _use_http() -> bool:
    return os.environ.get("CHESSAPP_USE_HTTP", "").strip().lower() in ("1", "true", "yes")


def _base() -> str:
    return cfg.chessapp_api_base_url()


async def import_pgn(
    pgn: str,
    *,
    user_id: int,
    source: str,
    source_game_id: str | None = None,
    opening_name: str | None = None,
    auto_analyze: bool = False,
) -> dict:
    if not _use_http():
        from chessapp.games.services.analysis_inprocess import import_pgn as _import

        try:
            return await _import(
                pgn,
                user_id=user_id,
                source=source,
                source_game_id=source_game_id,
                opening_name=opening_name,
                auto_analyze=auto_analyze,
            )
        except LookupError as e:
            raise ChessappClientError(str(e)) from e
        except RuntimeError as e:
            raise ChessappClientError(str(e)) from e

    payload = {
        "user_id": user_id,
        "source": source,
        "pgn": pgn,
        "auto_analyze": auto_analyze,
    }
    if source_game_id:
        payload["source_game_id"] = source_game_id
    if opening_name:
        payload["opening_name"] = opening_name
    async with httpx.AsyncClient(timeout=httpx.Timeout(120.0)) as client:
        res = await client.post(f"{_base()}/api/analysis/games/import", json=payload)
        if res.status_code >= 400:
            raise ChessappClientError(res.text or f"Import failed ({res.status_code})")
        return res.json()


async def process_game(game_id: int, *, background: bool = True) -> dict:
    if not _use_http():
        from chessapp.games.services.analysis_inprocess import process_game as _process

        try:
            return await _process(game_id, background=background)
        except LookupError as e:
            raise ChessappClientError(str(e)) from e
        except RuntimeError as e:
            raise ChessappClientError(str(e)) from e

    params = {"background": "true" if background else "false"}
    async with httpx.AsyncClient(timeout=httpx.Timeout(600.0)) as client:
        res = await client.post(
            f"{_base()}/api/analysis/games/{game_id}/process",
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
    if not _use_http():
        from chessapp.games.services.analysis_inprocess import fetch_game_detail as _fetch

        try:
            return await _fetch(game_id, fast=fast, include_themes=include_themes)
        except LookupError as e:
            raise ChessappClientError(str(e)) from e

    params = {
        "enrich_opening": "false" if fast else "true",
        "include_themes": "true" if include_themes else "false",
    }
    async with httpx.AsyncClient(timeout=httpx.Timeout(120.0)) as client:
        res = await client.get(f"{_base()}/api/analysis/games/{game_id}", params=params)
        if res.status_code == 404:
            raise ChessappClientError("Analysis game not found on chessapp server")
        if res.status_code >= 400:
            raise ChessappClientError(res.text or f"Fetch failed ({res.status_code})")
        return res.json()
