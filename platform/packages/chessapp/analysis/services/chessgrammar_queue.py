"""Queue + worker for ChessGrammar tactical motifs (rate-limited external API)."""

from __future__ import annotations

import logging
import threading
import time
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import and_, or_, select
from sqlalchemy import func
from sqlalchemy.orm import Session

from chessapp.analysis.core.config import settings
from chessapp.analysis.models.chessgrammar_queue_task import ChessGrammarQueueTask
from chessapp.analysis.models.game_position_theme import GamePositionTheme
from chessapp.analysis.services.game_theme_integration import load_themes_for_fen

logger = logging.getLogger(__name__)


def queue_enabled() -> bool:
    return bool(getattr(settings, "CHESSGRAMMAR_QUEUE_ENABLED", True))


def queue_rps() -> float:
    try:
        v = float(getattr(settings, "CHESSGRAMMAR_QUEUE_RPS", 0.5))
        return max(0.05, min(v, 10.0))
    except Exception:
        return 0.5


def queue_max_retries() -> int:
    try:
        v = int(getattr(settings, "CHESSGRAMMAR_QUEUE_MAX_RETRIES", 6))
        return max(0, min(v, 50))
    except Exception:
        return 6


def _chessgrammar_config_key() -> str:
    patterns = settings.chessgrammar_patterns()
    pattern_part = ",".join(sorted(patterns)) if patterns else "*"
    return (
        f"v1|{settings.CHESSGRAMMAR_DEPTH}|{pattern_part}|"
        f"{int(settings.CHESSGRAMMAR_WITH_SEQUENCE)}|{settings.CHESSGRAMMAR_MIN_CONFIDENCE}"
    )


def _upsert_position_themes(session: Session, game_position_id: int, themes: list[dict[str, Any]]) -> None:
    key = _chessgrammar_config_key()
    payload = __import__("json").dumps(themes)
    row = session.get(GamePositionTheme, int(game_position_id))
    if row is None:
        session.add(
            GamePositionTheme(
                game_position_id=int(game_position_id),
                themes_json=payload,
                config_key=key,
            )
        )
    else:
        row.themes_json = payload
        row.config_key = key
    session.flush()


def enqueue_theme_task(
    session: Session,
    *,
    game_position_id: int,
    fen: str,
    force: bool = False,
) -> bool:
    """
    Upsert a pending task for this game_position_id under the current chessgrammar config key.
    Returns True if a new task was created or re-queued.
    """
    cfg_key = _chessgrammar_config_key()
    existing = session.execute(
        select(ChessGrammarQueueTask).where(
            ChessGrammarQueueTask.game_position_id == int(game_position_id),
            ChessGrammarQueueTask.config_key == cfg_key,
        )
    ).scalar_one_or_none()
    if existing is not None:
        if force or existing.status in ("failed", "rate_limited", "done"):
            existing.status = "pending"
            existing.next_attempt_at = None
            existing.fen = str(fen)
            session.flush()
            return True
        return False

    row = ChessGrammarQueueTask(
        game_position_id=int(game_position_id),
        fen=str(fen),
        config_key=cfg_key,
        status="pending",
        attempts=0,
        next_attempt_at=None,
        last_error=None,
    )
    session.add(row)
    session.flush()
    return True


def pending_count_for_positions(session: Session, game_position_ids: list[int]) -> int:
    if not game_position_ids:
        return 0
    cfg_key = _chessgrammar_config_key()
    return int(
        session.execute(
            select(func.count(ChessGrammarQueueTask.id)).where(
                ChessGrammarQueueTask.config_key == cfg_key,
                ChessGrammarQueueTask.game_position_id.in_(game_position_ids),
                ChessGrammarQueueTask.status.in_(("pending", "running", "rate_limited")),
            )
        ).scalar_one()
        or 0
    )


def _next_backoff(attempts: int) -> datetime:
    # Exponential-ish backoff with cap.
    seconds = min(60 * 30, 5 * (2 ** max(0, attempts - 1)))
    return datetime.now(timezone.utc) + timedelta(seconds=seconds)


def drain_queue_once(session: Session, *, max_tasks: int = 10) -> dict[str, Any]:
    """
    Process up to max_tasks pending tasks. This is synchronous and rate-limited by sleep.
    """
    if max_tasks <= 0:
        return {"processed": 0, "ok": 0, "failed": 0, "rate_limited": 0}

    cfg_key = _chessgrammar_config_key()
    now = datetime.now(timezone.utc)
    stmt = (
        select(ChessGrammarQueueTask)
        .where(
            ChessGrammarQueueTask.config_key == cfg_key,
            ChessGrammarQueueTask.status.in_(("pending", "rate_limited")),
            or_(ChessGrammarQueueTask.next_attempt_at.is_(None), ChessGrammarQueueTask.next_attempt_at <= now),
        )
        .order_by(ChessGrammarQueueTask.updated_at.asc(), ChessGrammarQueueTask.id.asc())
        .limit(int(max_tasks))
    )
    tasks = list(session.execute(stmt).scalars().all())
    if not tasks:
        return {"processed": 0, "ok": 0, "failed": 0, "rate_limited": 0}

    rps = queue_rps()
    delay_s = 1.0 / rps if rps > 0 else 2.0

    processed = ok = failed = rate_limited = 0
    for t in tasks:
        processed += 1
        t.status = "running"
        session.flush()
        try:
            themes = load_themes_for_fen(t.fen)
            _upsert_position_themes(session, int(t.game_position_id), themes)
            t.status = "done"
            t.last_error = None
            ok += 1
        except Exception as e:
            # ChessGrammar client already folds HTTP errors into text.
            msg = str(e)
            t.attempts = int(t.attempts or 0) + 1
            t.last_error = msg[:500]
            if "429" in msg or "rate" in msg.lower():
                t.status = "rate_limited"
                t.next_attempt_at = _next_backoff(t.attempts)
                rate_limited += 1
            else:
                if t.attempts > queue_max_retries():
                    t.status = "failed"
                    failed += 1
                else:
                    t.status = "pending"
                    t.next_attempt_at = _next_backoff(t.attempts)
        finally:
            session.flush()
            time.sleep(delay_s)

    return {"processed": processed, "ok": ok, "failed": failed, "rate_limited": rate_limited}


# --- background worker (platform API process) ---

_worker_thread: threading.Thread | None = None
_stop = threading.Event()


def start_worker(*, poll_interval_s: float = 2.0) -> None:
    global _worker_thread
    if _worker_thread is not None and _worker_thread.is_alive():
        return
    if not queue_enabled():
        logger.info("ChessGrammar queue worker disabled")
        return

    _stop.clear()

    def _run() -> None:
        from chessapp.shared.database import SessionLocal

        logger.info("ChessGrammar queue worker started rps=%s", queue_rps())
        while not _stop.is_set():
            db = SessionLocal()
            try:
                res = drain_queue_once(db, max_tasks=6)
                db.commit()
            except Exception:
                db.rollback()
                logger.exception("ChessGrammar queue drain failed")
                res = {"processed": 0}
            finally:
                db.close()
            # If we did work, loop quickly; otherwise sleep.
            if int(res.get("processed") or 0) > 0:
                continue
            _stop.wait(timeout=max(0.5, float(poll_interval_s)))

        logger.info("ChessGrammar queue worker stopped")

    _worker_thread = threading.Thread(target=_run, name="chessgrammar-queue", daemon=True)
    _worker_thread.start()


def stop_worker() -> None:
    _stop.set()

