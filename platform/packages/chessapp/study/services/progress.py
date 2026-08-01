from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from chessapp.games.models import LineProgress


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def get_or_create_progress(db: Session, client_id: str, line_id: str) -> LineProgress:
    row = (
        db.query(LineProgress)
        .filter(LineProgress.client_id == client_id, LineProgress.line_id == line_id)
        .first()
    )
    if row:
        return row
    row = LineProgress(client_id=client_id, line_id=line_id, mastery=0.0)
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def record_progress(db: Session, client_id: str, line_id: str, *, completed: bool, failed: bool) -> LineProgress:
    row = get_or_create_progress(db, client_id, line_id)
    now = _utcnow()
    row.last_studied_at = now

    if completed:
        row.times_completed += 1
        row.current_streak += 1
        row.best_streak = max(row.best_streak, row.current_streak)
        row.mastery = min(100.0, row.mastery + 15.0)
        days = max(1, int(row.mastery / 20))
        row.next_review_at = now + timedelta(days=days)
    if failed:
        row.times_failed += 1
        row.current_streak = 0
        row.mastery = max(0.0, row.mastery - 12.0)
        row.next_review_at = now + timedelta(hours=4)

    db.commit()
    db.refresh(row)
    return row


def due_reviews(db: Session, client_id: str) -> list[LineProgress]:
    now = _utcnow()
    return (
        db.query(LineProgress)
        .filter(
            LineProgress.client_id == client_id,
            LineProgress.next_review_at.isnot(None),
            LineProgress.next_review_at <= now,
        )
        .order_by(LineProgress.next_review_at)
        .all()
    )
