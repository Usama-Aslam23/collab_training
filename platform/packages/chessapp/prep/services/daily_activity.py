"""Daily study goals, streaks, and activity charts."""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

from sqlalchemy.orm import Session

from chessapp.games.models import StudyDailyLog, StudySettings


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _today() -> date:
    return _utcnow().date()


def get_or_create_settings(db: Session, client_id: str) -> StudySettings:
    row = db.query(StudySettings).filter(StudySettings.client_id == client_id).first()
    if row:
        return row
    row = StudySettings(client_id=client_id, daily_goal_plies=30)
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def record_study_activity(
    db: Session,
    client_id: str,
    *,
    plies: int = 1,
    line_completed: bool = False,
) -> None:
    today = _today()
    row = (
        db.query(StudyDailyLog)
        .filter(StudyDailyLog.client_id == client_id, StudyDailyLog.study_date == today)
        .first()
    )
    if not row:
        row = StudyDailyLog(client_id=client_id, study_date=today, plies_studied=0, lines_completed=0)
        db.add(row)
    row.plies_studied = (row.plies_studied or 0) + plies
    if line_completed:
        row.lines_completed = (row.lines_completed or 0) + 1
    row.updated_at = _utcnow()
    db.commit()


def compute_streak(db: Session, client_id: str) -> int:
    today = _today()
    streak = 0
    d = today
    while True:
        row = (
            db.query(StudyDailyLog)
            .filter(
                StudyDailyLog.client_id == client_id,
                StudyDailyLog.study_date == d,
                StudyDailyLog.plies_studied > 0,
            )
            .first()
        )
        if not row:
            if d == today:
                d -= timedelta(days=1)
                continue
            break
        streak += 1
        d -= timedelta(days=1)
    return streak


def dashboard_stats(db: Session, client_id: str) -> dict:
    settings = get_or_create_settings(db, client_id)
    today = _today()
    today_row = (
        db.query(StudyDailyLog)
        .filter(StudyDailyLog.client_id == client_id, StudyDailyLog.study_date == today)
        .first()
    )
    today_plies = (today_row.plies_studied or 0) if today_row else 0
    goal = settings.daily_goal_plies
    streak = compute_streak(db, client_id)

    week: list[dict] = []
    for i in range(6, -1, -1):
        d = today - timedelta(days=i)
        row = (
            db.query(StudyDailyLog)
            .filter(StudyDailyLog.client_id == client_id, StudyDailyLog.study_date == d)
            .first()
        )
        week.append(
            {
                "date": d.isoformat(),
                "plies": (row.plies_studied or 0) if row else 0,
                "lines_completed": (row.lines_completed or 0) if row else 0,
            }
        )

    return {
        "daily_goal_plies": goal,
        "today_plies": today_plies,
        "goal_met": today_plies >= goal,
        "goal_progress_pct": min(100, round(100 * today_plies / goal)) if goal else 100,
        "current_streak_days": streak,
        "week": week,
    }
