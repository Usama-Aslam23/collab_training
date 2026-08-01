"""Background entrypoint for game processing (FastAPI BackgroundTasks)."""

from __future__ import annotations

import logging
from concurrent.futures import Future, ThreadPoolExecutor

from app.db.database import SessionLocal
from app.services.game_insights.pipeline import process_game
from app.services.stockfish_pool import game_processing_max_parallel, init_stockfish_pool

logger = logging.getLogger(__name__)

_executor: ThreadPoolExecutor | None = None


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


def _run_process_game(game_id: int) -> None:
    db = SessionLocal()
    try:
        process_game(db, game_id)
        db.commit()
    except Exception:
        db.rollback()
        logger.exception("background process_game failed game_id=%s", game_id)
    finally:
        db.close()


def process_game_background(game_id: int) -> Future[None] | None:
    """
    Queue full game processing on the shared thread pool.
    Returns the Future when the pool is used; None if Stockfish is not configured.
    """
    try:
        init_stockfish_pool()
    except ValueError:
        logger.warning("process_game_background skipped game_id=%s: STOCKFISH_PATH not set", game_id)
        return None
    return _get_executor().submit(_run_process_game, game_id)
