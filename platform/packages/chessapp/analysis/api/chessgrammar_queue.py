from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from chessapp.analysis.models.chessgrammar_queue_task import ChessGrammarQueueTask
from chessapp.analysis.services.chessgrammar_queue import _chessgrammar_config_key
from chessapp.shared.database import get_db

router = APIRouter(prefix="/api/analysis/chessgrammar-queue", tags=["analysis"])


@router.get("/status")
def queue_status(
    config_key: str | None = Query(
        None,
        description="Optional explicit config_key; defaults to current chessgrammar settings key.",
    ),
    db: Session = Depends(get_db),
) -> dict:
    """
    Status for the ChessGrammar motif extraction queue.

    Use to show: pending count, failed count, and next retry time.
    """
    key = (config_key or "").strip() or _chessgrammar_config_key()
    rows = list(
        db.execute(
            select(ChessGrammarQueueTask.status, func.count(ChessGrammarQueueTask.id))
            .where(ChessGrammarQueueTask.config_key == key)
            .group_by(ChessGrammarQueueTask.status)
        ).all()
    )
    counts = {str(status): int(n) for status, n in rows}

    next_retry = db.execute(
        select(func.min(ChessGrammarQueueTask.next_attempt_at)).where(
            ChessGrammarQueueTask.config_key == key,
            ChessGrammarQueueTask.status.in_(("pending", "rate_limited")),
            ChessGrammarQueueTask.next_attempt_at.is_not(None),
        )
    ).scalar_one_or_none()

    sample_pending = list(
        db.execute(
            select(ChessGrammarQueueTask.id, ChessGrammarQueueTask.game_position_id)
            .where(
                ChessGrammarQueueTask.config_key == key,
                ChessGrammarQueueTask.status.in_(("pending", "rate_limited", "running")),
            )
            .order_by(ChessGrammarQueueTask.updated_at.asc())
            .limit(8)
        ).all()
    )

    return {
        "ok": True,
        "config_key": key,
        "counts": counts,
        "next_retry_at": next_retry.isoformat().replace("+00:00", "Z") if next_retry else None,
        "server_time": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "sample_pending": [
            {"task_id": int(tid), "game_position_id": int(gpid)} for tid, gpid in sample_pending
        ],
    }

