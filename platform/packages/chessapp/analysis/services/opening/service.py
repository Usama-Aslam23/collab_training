"""Opening book service: cache → source → normalize. Never blocks Stockfish analysis."""

from __future__ import annotations

import asyncio
import logging
import time
from typing import Any

import chess
from sqlalchemy.orm import Session

from chessapp.analysis.core.config import settings
from chessapp.analysis.schemas.opening import OpeningInfo
from chessapp.analysis.services.opening.cache_store import get_cached, set_cached
from chessapp.analysis.services.opening.normalize import empty_opening, normalize_lichess_masters_or_lichess
from chessapp.analysis.services.opening.position_key import cache_key, halfmove_count, parse_to_board
from chessapp.analysis.services.opening.sources.base import OpeningDataSource
from chessapp.analysis.services.opening.sources.lichess import LichessExplorerSource, LichessMastersSource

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
            from chessapp.analysis.db.database import SessionLocal

            db = SessionLocal()
            try:
                return get_cached(db, ck)
            finally:
                db.close()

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
            from chessapp.analysis.db.database import SessionLocal
            from chessapp.shared.sqlite_lock import is_sqlite_database, sqlite_retry, sqlite_write_lock

            db = SessionLocal()
            try:
                def _do() -> None:
                    with sqlite_write_lock():
                        set_cached(
                            db,
                            cache_key=ck,
                            provider=self._source.name,
                            info=info,
                            ttl_seconds=settings.OPENING_CACHE_TTL_SECONDS,
                        )
                        db.commit()

                if is_sqlite_database():
                    sqlite_retry(_do, session=db)
                else:
                    _do()
            finally:
                db.close()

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

        Intended for explicit on-demand requests (e.g. agent game detail), not the Stockfish pipeline.
        Only queries within the configured opening ply window; deduplicates by FEN per request.
        """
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

    async def enrich_opening_for_insights(self, positions: list[dict[str, Any]]) -> None:
        """
        Minimal Lichess use during Stockfish analysis: fetch book stats from the
        pre-move position for each opening ply, stopping once the game leaves book.

        Not used when browsing a game in the UI (that uses per-FEN `/api/analysis/opening`).
        """
        if not positions:
            return

        by_ply = {int(p.get("ply_number") or 0): p for p in positions}
        memo: dict[str, OpeningInfo] = {}
        saw_opening_name = False

        for ply in range(1, settings.OPENING_MAX_PLY_NUMBER + 1):
            pos = by_ply.get(ply)
            if not pos:
                break
            prev = by_ply.get(ply - 1)
            if not prev:
                continue
            fen = (prev.get("fen") or "").strip()
            if not fen:
                continue
            if fen not in memo:
                memo[fen] = await self.get_opening_data(fen)
            info = memo[fen]
            pos["opening_data"] = info
            if (info.opening.name or "").strip():
                saw_opening_name = True
            if self._played_move_left_book(pos, info) and saw_opening_name:
                break

    @staticmethod
    def _played_move_left_book(pos: dict[str, Any], info: OpeningInfo) -> bool:
        played_uci = (pos.get("move_uci") or "").strip()
        if not played_uci:
            return False
        data = info.model_dump(by_alias=True) if hasattr(info, "model_dump") else info
        moves = data.get("moves") or []
        match = next(
            (
                m
                for m in moves
                if (m.get("uci") if isinstance(m, dict) else getattr(m, "uci", None)) == played_uci
            ),
            None,
        )
        if match is None:
            return True
        pop = float(
            match.get("popularity") if isinstance(match, dict) else getattr(match, "popularity", 0) or 0
        )
        # Book exit = novelty or very rare; do not use `is_book` (often false on startpos cache rows).
        return pop < 0.01


def get_opening_service(session: Session, source: OpeningDataSource | None = None) -> OpeningService:
    if source is None:
        # Default to `/masters` so opening lookup works out-of-the-box without a token.
        # If a Lichess token is configured, prefer the richer `/lichess` dataset.
        if (settings.LICHESS_TOKEN or "").strip():
            source = LichessExplorerSource()
        else:
            source = LichessMastersSource()
    return OpeningService(session=session, source=source)
