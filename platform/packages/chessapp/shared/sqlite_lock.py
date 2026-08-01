"""Serialize SQLite writes across API handlers and background analysis threads."""

from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable
from contextlib import contextmanager
from typing import TypeVar

from sqlalchemy.exc import OperationalError, PendingRollbackError
from sqlalchemy.orm import Session

from chessapp.shared.config import settings

logger = logging.getLogger(__name__)

_write_lock = threading.Lock()
T = TypeVar("T")


def is_sqlite_database() -> bool:
    return settings().is_sqlite()


def _rollback_session(session: Session | None) -> None:
    if session is None:
        return
    try:
        session.rollback()
    except Exception:
        pass


def sqlite_retry(
    fn: Callable[[], T],
    *,
    session: Session | None = None,
    max_attempts: int = 60,
    delay_seconds: float = 0.25,
) -> T:
    """Retry SQLite writes when the DB is busy (API + analysis sharing one file)."""
    if not is_sqlite_database():
        return fn()
    last: Exception | None = None
    for attempt in range(max_attempts):
        try:
            return fn()
        except (OperationalError, PendingRollbackError) as e:
            last = e
            msg = str(e).lower()
            if "locked" not in msg and "busy" not in msg and "rollback" not in msg:
                raise
            _rollback_session(session)
            if attempt + 1 >= max_attempts:
                break
            time.sleep(delay_seconds)
    assert last is not None
    raise last


@contextmanager
def sqlite_write_lock():
    """
    Hold while committing analysis pipeline work on SQLite.

    Postgres is a no-op. Nested acquisition from the same thread is not supported;
    acquire only at the outer boundary (e.g. one lock per process_game commit).
    """
    if not is_sqlite_database():
        yield
        return
    _write_lock.acquire()
    try:
        yield
    finally:
        _write_lock.release()
