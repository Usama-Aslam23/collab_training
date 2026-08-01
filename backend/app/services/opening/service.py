"""Opening book service: cache → source → normalize. Never blocks Stockfish analysis."""

from __future__ import annotations

import asyncio
import logging
import time
from typing import Any

import chess
from sqlalchemy.orm import Session

from app.core.config import settings
from app.schemas.opening import OpeningInfo
from app.services.opening.cache_store import get_cached, set_cached
from app.services.opening.normalize import empty_opening, normalize_lichess_masters_or_lichess
from app.services.opening.position_key import cache_key, halfmove_count, parse_to_board
from app.services.opening.sources.base import OpeningDataSource
from app.services.opening.sources.lichess import LichessExplorerSource

logger = logging.getLogger(__name__)


class OpeningService:
    """
    Provider-agnostic opening statistics. Default source: Lichess aggregate DB.

    `get_opening_data` is async-friendly: DB cache runs in a thread pool; HTTP uses httpx async.
    """

    def __init__(self, session: Session, source: OpeningDataSource | None = None) -> None:
        self._session = session
        self._source: OpeningDataSource = source or LichessExplorerSource()

    async def get_opening_data(self, position: str) -> OpeningInfo:
        """
        Return opening stats for a FEN or comma-separated UCI list from the start position.

        On any failure, returns an empty OpeningInfo (never raises to callers).
        """
        t0 = time.perf_counter()

        try:
            board = parse_to_board(position)
        except Exception as e:
            logger.info("opening position parse skipped: %s", e)
            return empty_opening()

        if halfmove_count(board) > settings.OPENING_MAX_PLY_NUMBER:
            return empty_opening()

        ck = cache_key(self._source.name, "standard", board)

        def _read_cache() -> OpeningInfo | None:
            return get_cached(self._session, ck)

        cached = await asyncio.to_thread(_read_cache)
        if cached is not None:
            logger.info(
                "opening_cache hit provider=%s key_prefix=%s latency_ms=%.2f",
                self._source.name,
                ck[:16],
                (time.perf_counter() - t0) * 1000,
            )
            return cached

        logger.info("opening_cache miss provider=%s key_prefix=%s", self._source.name, ck[:16])

        raw: dict[str, Any] | None = None
        try:
            raw = await self._source.fetch_raw(
                board=board,
                fen_for_request=board.fen(),
                play_uci="",
            )
        except Exception as e:
            logger.warning("opening fetch failed: %s", e)

        if not raw:
            logger.info(
                "opening_cache store_empty provider=%s latency_ms=%.2f",
                self._source.name,
                (time.perf_counter() - t0) * 1000,
            )
            return empty_opening()

        info = normalize_lichess_masters_or_lichess(raw, board=board)

        def _write_cache() -> None:
            set_cached(
                self._session,
                cache_key=ck,
                provider=self._source.name,
                info=info,
                ttl_seconds=settings.OPENING_CACHE_TTL_SECONDS,
            )

        try:
            await asyncio.to_thread(_write_cache)
        except Exception as e:
            logger.warning("opening cache write failed: %s", e)

        logger.info(
            "opening_fetch ok provider=%s moves=%s latency_ms=%.2f",
            self._source.name,
            len(info.moves),
            (time.perf_counter() - t0) * 1000,
        )
        return info

    async def enrich_game_positions(self, positions: list[dict[str, Any]]) -> None:
        """
        Attach `opening_data` to each position dict (mutates in place).

        Only queries within the configured opening ply window. Skips when disabled or no token.
        Deduplicates by FEN within this request to avoid duplicate API calls.
        """
        if not settings.OPENING_ENRICH_GAME_DETAIL:
            return
        if not (settings.LICHESS_TOKEN or "").strip():
            logger.debug("opening enrich skipped: LICHESS_TOKEN unset")
            return

        memo: dict[str, OpeningInfo] = {}
        for p in positions:
            ply = int(p.get("ply_number", 999))
            if ply >= settings.OPENING_MAX_PLY_NUMBER:
                continue
            fen = (p.get("fen") or "").strip()
            if not fen:
                continue
            if fen in memo:
                p["opening_data"] = memo[fen]
                continue
            info = await self.get_opening_data(fen)
            memo[fen] = info
            p["opening_data"] = info


def get_opening_service(session: Session, source: OpeningDataSource | None = None) -> OpeningService:
    return OpeningService(session=session, source=source)
