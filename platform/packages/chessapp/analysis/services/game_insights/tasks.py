"""Background entrypoint for game processing (shared thread pool)."""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor

from chessapp.analysis.db.database import SessionLocal
from chessapp.analysis.models.game import Game
from chessapp.analysis.services.game_insights.pipeline import process_game
from chessapp.analysis.services.stockfish_pool import game_processing_max_parallel, init_stockfish_pool
from chessapp.shared.sqlite_lock import sqlite_write_lock

logger = logging.getLogger(__name__)

_executor: ThreadPoolExecutor | None = None
_active_games: set[int] = set()
_active_futures: dict[int, Future[None]] = {}
_active_lock = threading.Lock()


def _get_executor() -> ThreadPoolExecutor:
    global _executor
    if _executor is None:
        workers = game_processing_max_parallel()
        _executor = ThreadPoolExecutor(
            max_workers=workers,
            thread_name_prefix="game-process",
        )
        logger.info("Game processing thread pool started max_workers=%s", workers)
    return _executor


def shutdown_game_processing_executor() -> None:
    global _executor
    if _executor is None:
        return
    _executor.shutdown(wait=True, cancel_futures=False)
    _executor = None
    logger.info("Game processing thread pool shut down")


def is_game_processing(game_id: int) -> bool:
    """True while a worker thread is running process_game for this id."""
    with _active_lock:
        fut = _active_futures.get(game_id)
        return fut is not None and not fut.done()


def get_active_future(game_id: int) -> Future[None] | None:
    with _active_lock:
        fut = _active_futures.get(game_id)
        if fut is not None and not fut.done():
            return fut
        return None


def _sqlite_commit(session) -> None:
    from chessapp.shared.sqlite_lock import is_sqlite_database, sqlite_retry, sqlite_write_lock

    if is_sqlite_database():

        def _do() -> None:
            with sqlite_write_lock():
                session.commit()

        sqlite_retry(_do)
    else:
        session.commit()


def abandon_background_processing(game_id: int) -> None:
    """
    Drop in-memory background claims so inline process_game can run.
    Does not wait for a running thread to finish (orphan threads may still exit).
    """
    with _active_lock:
        _active_futures.pop(game_id, None)
        _active_games.discard(game_id)
    reset_stale_processing(game_id, force=True)


def reset_stale_processing(game_id: int, *, force: bool = False) -> None:
    """
    If DB says processing/pending but no worker is active (crash/reload),
    reset processing -> pending so a new worker can be queued.
    """
    if not force:
        with _active_lock:
            if game_id in _active_games:
                return
            fut = _active_futures.get(game_id)
            if fut is not None and not fut.done():
                return

    db = SessionLocal()
    try:
        game = db.get(Game, game_id)
        if game is None:
            return
        status = (game.insights_status or "").lower()
        if status == "processing":
            game.insights_status = "pending"
            game.insights_error = None
            _sqlite_commit(db)
            logger.info("reset stale processing -> pending game_id=%s", game_id)
    except Exception:
        db.rollback()
        logger.exception("reset_stale_processing failed game_id=%s", game_id)
    finally:
        db.close()


def _mark_game_failed(game_id: int, message: str) -> None:
    from chessapp.analysis.services.game_insights.pipeline import _write_insights_status

    try:
        _write_insights_status(game_id, "failed", message[:500])
    except Exception:
        logger.exception("could not mark game_id=%s failed", game_id)


def _run_process_game(game_id: int) -> None:
    """
    Run the full pipeline. On SQLite, process_game uses its own short-lived sessions;
    do not wrap the entire run in a single commit/lock.
    """
    from chessapp.shared.sqlite_lock import is_sqlite_database

    if is_sqlite_database():
        try:
            db = SessionLocal()
            try:
                process_game(db, game_id)
            finally:
                db.close()
        except Exception as e:
            logger.exception("background process_game failed game_id=%s", game_id)
            _mark_game_failed(game_id, str(e))
            raise
        return

    db = SessionLocal()
    try:
        process_game(db, game_id)
        _sqlite_commit(db)
    except Exception as e:
        db.rollback()
        logger.exception("background process_game failed game_id=%s", game_id)
        _mark_game_failed(game_id, str(e))
        raise
    finally:
        db.close()


def process_game_background(
    game_id: int,
    *,
    on_complete: Callable[[Future[None]], None] | None = None,
) -> Future[None] | None:
    """
    Queue full game processing on the shared thread pool.
    Returns the Future when queued; None if Stockfish is not configured.
    Reuses the in-flight Future when the same game_id is already running.
    """
    try:
        init_stockfish_pool()
    except ValueError:
        logger.warning("process_game_background skipped game_id=%s: STOCKFISH_PATH not set", game_id)
        return None

    with _active_lock:
        existing = _active_futures.get(game_id)
        if existing is not None and not existing.done():
            logger.debug("process_game_background reusing future game_id=%s", game_id)
            if on_complete is not None:
                existing.add_done_callback(on_complete)
            return existing

    def _wrapped() -> None:
        try:
            _run_process_game(game_id)
        finally:
            with _active_lock:
                _active_games.discard(game_id)
                _active_futures.pop(game_id, None)

    with _active_lock:
        _active_games.add(game_id)

    fut = _get_executor().submit(_wrapped)

    with _active_lock:
        _active_futures[game_id] = fut

    if on_complete is not None:
        fut.add_done_callback(on_complete)
    return fut
