from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from chessapp.games.models import PrepLineProgress, PrepMoveProgress


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def get_or_create_line_progress(db: Session, client_id: str, prep_line_id: str) -> PrepLineProgress:
    row = (
        db.query(PrepLineProgress)
        .filter(
            PrepLineProgress.client_id == client_id,
            PrepLineProgress.prep_line_id == prep_line_id,
        )
        .first()
    )
    if row:
        return row
    row = PrepLineProgress(client_id=client_id, prep_line_id=prep_line_id)
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def record_prep_line_result(
    db: Session,
    client_id: str,
    prep_line_id: str,
    *,
    completed: bool,
    failed: bool,
) -> PrepLineProgress:
    row = get_or_create_line_progress(db, client_id, prep_line_id)
    now = _utcnow()
    row.last_studied_at = now
    if completed:
        row.times_completed += 1
        row.current_streak += 1
        row.best_streak = max(row.best_streak, row.current_streak)
        row.mastery = min(100.0, row.mastery + 12.0)
        days = max(1, int(row.mastery / 12))
        row.next_review_at = now + timedelta(days=days)
    if failed:
        row.times_failed += 1
        row.current_streak = 0
        row.mastery = max(0.0, row.mastery - 10.0)
        row.next_review_at = now + timedelta(hours=4)
    db.commit()
    db.refresh(row)
    return row


def get_or_create_step(db: Session, client_id: str, prep_line_id: str, step_index: int) -> PrepMoveProgress:
    row = (
        db.query(PrepMoveProgress)
        .filter(
            PrepMoveProgress.client_id == client_id,
            PrepMoveProgress.prep_line_id == prep_line_id,
            PrepMoveProgress.step_index == step_index,
        )
        .first()
    )
    if row:
        return row
    row = PrepMoveProgress(
        client_id=client_id, prep_line_id=prep_line_id, step_index=step_index
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def record_prep_step_result(
    db: Session,
    client_id: str,
    prep_line_id: str,
    step_index: int,
    *,
    correct: bool,
) -> PrepMoveProgress:
    row = get_or_create_step(db, client_id, prep_line_id, step_index)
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
