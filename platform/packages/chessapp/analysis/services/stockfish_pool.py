"""
Long-lived Stockfish process pool for reuse across position and game analysis.
"""

from __future__ import annotations

import logging
import queue
import threading
import time
from contextlib import contextmanager
from typing import TYPE_CHECKING, Iterator

import chess.engine

from chessapp.analysis.core.config import settings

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


def respawn_engine(engine: chess.engine.SimpleEngine, *, path: str) -> chess.engine.SimpleEngine:
    """
    Best-effort kill + respawn a wedged engine instance.
    Used when python-chess calls time out or the engine terminates.
    """
    try:
        engine.quit()
    except Exception:
        try:
            engine.kill()
        except Exception:
            pass
    return spawn_stockfish_engine(path)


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

    def _ping_ok(self, engine: chess.engine.SimpleEngine) -> bool:
        try:
            engine.ping()
            return True
        except Exception:
            return False

    def _take(self, *, timeout: float | None = 120.0) -> chess.engine.SimpleEngine:
        """Return a pooled engine; replace dead processes (e.g. after stop-dev killed stockfish)."""
        deadline = time.monotonic() + (timeout or 120.0)
        while time.monotonic() < deadline:
            wait = max(0.05, deadline - time.monotonic())
            try:
                engine = self._available.get(timeout=wait)
            except queue.Empty:
                break
            if self._ping_ok(engine):
                return engine
            logger.warning("replacing dead Stockfish engine in pool")
            try:
                engine.quit()
            except Exception:
                try:
                    engine.kill()
                except Exception:
                    pass
            try:
                fresh = spawn_stockfish_engine(self._path)
                self.replace(engine, fresh)
                return fresh
            except Exception:
                logger.exception("failed to respawn Stockfish engine")
        logger.warning("Stockfish pool exhausted (size=%s); spawning ephemeral engine", self._size)
        return spawn_stockfish_engine(self._path)

    def _release(self, engine: chess.engine.SimpleEngine) -> None:
        try:
            self._available.put_nowait(engine)
        except queue.Full:
            try:
                engine.quit()
            except Exception:
                try:
                    engine.kill()
                except Exception:
                    pass

    @contextmanager
    def acquire(self, *, timeout: float | None = 120.0) -> Iterator[chess.engine.SimpleEngine]:
        engine = self._take(timeout=timeout)
        try:
            yield engine
        finally:
            self._release(engine)

    def replace(self, old: chess.engine.SimpleEngine, new: chess.engine.SimpleEngine) -> None:
        """Replace an engine instance in the pool after a respawn."""
        try:
            idx = self._all.index(old)
            self._all[idx] = new
        except ValueError:
            # Should not happen; fall back to tracking it anyway.
            self._all.append(new)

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
    """Pool must cover (parallel games × parallel positions per game) or workers block on _take."""
    configured = max(1, min(32, int(settings.STOCKFISH_POOL_SIZE)))
    games = max(1, int(settings.GAME_PROCESSING_MAX_PARALLEL))
    pos = max(1, int(settings.STOCKFISH_POSITION_MAX_PARALLEL))
    return max(configured, games * pos + 1)


def game_processing_max_parallel() -> int:
    cap = max(1, min(stockfish_pool_size(), settings.GAME_PROCESSING_MAX_PARALLEL))
    if settings.DATABASE_URL.startswith("sqlite"):
        return 1
    return cap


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
