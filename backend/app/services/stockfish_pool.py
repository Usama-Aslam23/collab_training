"""
Long-lived Stockfish process pool for reuse across position and game analysis.
"""

from __future__ import annotations

import logging
import queue
import threading
from contextlib import contextmanager
from typing import TYPE_CHECKING, Iterator

import chess.engine

from app.core.config import settings

if TYPE_CHECKING:
    pass

logger = logging.getLogger(__name__)

_pool: "StockfishPool | None" = None
_pool_lock = threading.Lock()


def stockfish_threads() -> int:
    return max(1, min(512, settings.STOCKFISH_THREADS))


def stockfish_position_max_parallel() -> int:
    return max(1, min(stockfish_pool_size(), settings.STOCKFISH_POSITION_MAX_PARALLEL))


def configure_stockfish_engine(engine: chess.engine.SimpleEngine) -> None:
    """Apply UCI options (Threads, etc.) after popen."""
    engine.configure({"Threads": stockfish_threads()})


def spawn_stockfish_engine(path: str) -> chess.engine.SimpleEngine:
    engine = chess.engine.SimpleEngine.popen_uci(path)
    configure_stockfish_engine(engine)
    return engine


class StockfishPool:
    """Fixed-size pool of UCI engines; callers acquire one engine at a time."""

    def __init__(self, path: str, size: int) -> None:
        if size < 1:
            raise ValueError("pool size must be at least 1")
        self._path = path
        self._size = size
        self._available: queue.Queue[chess.engine.SimpleEngine] = queue.Queue(maxsize=size)
        self._all: list[chess.engine.SimpleEngine] = []
        for _ in range(size):
            engine = spawn_stockfish_engine(path)
            self._all.append(engine)
            self._available.put(engine)
        logger.info(
            "Stockfish pool started path=%s size=%s threads_per_engine=%s",
            path,
            size,
            stockfish_threads(),
        )

    @property
    def size(self) -> int:
        return self._size

    @contextmanager
    def acquire(self) -> Iterator[chess.engine.SimpleEngine]:
        engine = self._available.get()
        try:
            yield engine
        finally:
            self._available.put(engine)

    def shutdown(self) -> None:
        seen: set[int] = set()
        while True:
            try:
                engine = self._available.get_nowait()
            except queue.Empty:
                break
            eid = id(engine)
            if eid not in seen:
                seen.add(eid)
                try:
                    engine.quit()
                except Exception:
                    logger.exception("error quitting pooled Stockfish engine")
        for engine in self._all:
            if id(engine) in seen:
                continue
            try:
                engine.quit()
            except Exception:
                logger.exception("error quitting pooled Stockfish engine")
        self._all.clear()
        logger.info("Stockfish pool shut down")


def stockfish_pool_size() -> int:
    return max(1, min(32, settings.STOCKFISH_POOL_SIZE))


def game_processing_max_parallel() -> int:
    return max(1, min(stockfish_pool_size(), settings.GAME_PROCESSING_MAX_PARALLEL))


def init_stockfish_pool() -> StockfishPool | None:
    """Start the global pool if STOCKFISH_PATH is set. Idempotent."""
    global _pool
    path = (settings.STOCKFISH_PATH or "").strip()
    if not path:
        return None
    with _pool_lock:
        if _pool is not None:
            return _pool
        size = stockfish_pool_size()
        _pool = StockfishPool(path, size)
        return _pool


def get_stockfish_pool() -> StockfishPool:
    pool = init_stockfish_pool()
    if pool is None:
        raise ValueError("STOCKFISH_PATH is not set")
    return pool


def shutdown_stockfish_pool() -> None:
    global _pool
    with _pool_lock:
        if _pool is None:
            return
        try:
            _pool.shutdown()
        finally:
            _pool = None
