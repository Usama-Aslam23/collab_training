from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from chessapp.games.models import MoveProgress


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def get_or_create(db: Session, client_id: str, line_id: str, step_index: int) -> MoveProgress:
    row = (
        db.query(MoveProgress)
        .filter(
            MoveProgress.client_id == client_id,
            MoveProgress.line_id == line_id,
            MoveProgress.step_index == step_index,
        )
        .first()
    )
    if row:
        return row
    row = MoveProgress(client_id=client_id, line_id=line_id, step_index=step_index)
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def record_step_result(
    db: Session,
    client_id: str,
    line_id: str,
    step_index: int,
    *,
    correct: bool,
) -> MoveProgress:
    row = get_or_create(db, client_id, line_id, step_index)
    now = _utcnow()
    row.last_studied_at = now
    if correct:
        row.times_correct += 1
        row.mastery = min(100.0, row.mastery + 18.0)
        days = max(1, int(row.mastery / 15))
        row.next_review_at = now + timedelta(days=days)
    else:
        row.times_failed += 1
        row.mastery = max(0.0, row.mastery - 15.0)
        row.next_review_at = now + timedelta(hours=2)
    db.commit()
    db.refresh(row)
    return row


def weak_steps(db: Session, client_id: str, line_id: str) -> list[MoveProgress]:
    return (
        db.query(MoveProgress)
        .filter(
            MoveProgress.client_id == client_id,
            MoveProgress.line_id == line_id,
            MoveProgress.times_failed > 0,
        )
        .order_by(MoveProgress.mastery.asc(), MoveProgress.times_failed.desc())
        .all()
    )


def due_weak_steps(db: Session, client_id: str, line_id: str | None = None) -> list[MoveProgress]:
    now = _utcnow()
    q = db.query(MoveProgress).filter(
        MoveProgress.client_id == client_id,
        MoveProgress.next_review_at.isnot(None),
        MoveProgress.next_review_at <= now,
    )
    if line_id:
        q = q.filter(MoveProgress.line_id == line_id)
    return q.order_by(MoveProgress.mastery.asc()).all()
