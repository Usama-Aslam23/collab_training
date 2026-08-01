"""Lichess Opening Explorer HTTP client (masters or lichess aggregate)."""

from __future__ import annotations

import logging
from typing import Any

import chess
import httpx

from chessapp.analysis.core.config import settings

logger = logging.getLogger(__name__)


async def _get_json(client: httpx.AsyncClient, url: str, params: dict[str, str], headers: dict[str, str]) -> dict[str, Any] | None:
    last_err: Exception | None = None
    for attempt in range(max(1, settings.OPENING_API_RETRIES)):
        try:
            resp = await client.get(url, params=params, headers=headers)
            if resp.status_code == 200:
                data = resp.json()
                return data if isinstance(data, dict) else None
            if resp.status_code in (401, 403, 429):
                logger.warning(
                    "Lichess explorer HTTP %s (attempt %s)",
                    resp.status_code,
                    attempt + 1,
                )
            else:
                logger.warning(
                    "Lichess explorer HTTP %s: %s",
                    resp.status_code,
                    resp.text[:200],
                )
        except Exception as e:
            last_err = e
            logger.warning("Lichess explorer request error (attempt %s): %s", attempt + 1, e)
    if last_err:
        logger.error("Lichess explorer failed after retries: %s", last_err)
    return None


class LichessExplorerSource:
    """Fetches `/lichess` aggregate stats (rated player games)."""

    name = "lichess"

    def __init__(self) -> None:
        self._base = settings.OPENING_EXPLORER_BASE_URL.rstrip("/")
        self._token = (settings.LICHESS_TOKEN or "").strip()
        self._timeout = settings.OPENING_API_TIMEOUT_SECONDS

    def _headers(self) -> dict[str, str]:
        h = {"Accept": "application/json", "User-Agent": "chessapp-opening-service/1.0"}
        if self._token:
            h["Authorization"] = f"Bearer {self._token}"
        return h

    async def fetch_raw(
        self,
        *,
        board: chess.Board,
        fen_for_request: str,
        play_uci: str,
    ) -> dict[str, Any] | None:
        if board.chess960:
            logger.debug("skip Lichess explorer: Chess960")
            return None
        if not self._token:
            logger.debug("skip Lichess explorer: LICHESS_TOKEN not set")
            return None

        url = f"{self._base}/lichess"
        params = {
            "variant": "standard",
            "fen": fen_for_request,
            "play": play_uci,
            "moves": "12",
            "topGames": "0",
            "recentGames": "0",
            "speeds": settings.OPENING_LICHESS_SPEEDS,
            "ratings": settings.OPENING_LICHESS_RATINGS,
        }
        async with httpx.AsyncClient(timeout=self._timeout) as client:
            return await _get_json(client, url, params, self._headers())


class LichessMastersSource(LichessExplorerSource):
    """Fetches `/masters` database."""

    name = "lichess_masters"

    async def fetch_raw(
        self,
        *,
        board: chess.Board,
        fen_for_request: str,
        play_uci: str,
    ) -> dict[str, Any] | None:
        if board.chess960:
            return None
        # `/masters` does not require auth. We keep auth optional (higher rate limits if set).

        url = f"{self._base}/masters"
        params = {
            "fen": fen_for_request,
            "play": play_uci,
            "moves": "12",
            "topGames": "0",
        }
        async with httpx.AsyncClient(timeout=self._timeout) as client:
            return await _get_json(client, url, params, self._headers())
