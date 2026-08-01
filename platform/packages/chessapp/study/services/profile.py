"""Lightweight study profiles (account sync across devices)."""

from __future__ import annotations

import secrets
import uuid

from sqlalchemy.orm import Session

from chessapp.games.models import LineProgress, MoveProgress, StudyProfile
from chessapp.shared.users import get_or_create_user_for_client_id


def create_profile(db: Session, display_name: str, client_id: str) -> StudyProfile:
    token = secrets.token_urlsafe(32)
    name = display_name.strip() or "Student"
    user = get_or_create_user_for_client_id(db, client_id, display_name=name)
    profile = StudyProfile(
        id=str(uuid.uuid4()),
        user_id=user.id,
        display_name=name,
        token=token,
        primary_client_id=client_id,
    )
    db.add(profile)
    db.commit()
    db.refresh(profile)
    return profile


def get_profile_by_token(db: Session, token: str) -> StudyProfile | None:
    return db.query(StudyProfile).filter(StudyProfile.token == token).first()


def link_client_to_profile(db: Session, profile: StudyProfile, client_id: str) -> str:
    """Merge progress from client_id into profile's primary_client_id. Returns canonical id."""
    primary = profile.primary_client_id
    if client_id == primary:
        if profile.user_id is None:
            profile.user_id = get_or_create_user_for_client_id(
                db, primary, display_name=profile.display_name
            ).id
            db.commit()
        return primary

    for row in db.query(LineProgress).filter(LineProgress.client_id == client_id).all():
        existing = (
            db.query(LineProgress)
            .filter(LineProgress.client_id == primary, LineProgress.line_id == row.line_id)
            .first()
        )
        if existing:
            existing.mastery = max(existing.mastery, row.mastery)
            existing.times_completed += row.times_completed
            existing.times_failed += row.times_failed
            existing.best_streak = max(existing.best_streak, row.best_streak)
            existing.current_streak = max(existing.current_streak, row.current_streak)
            db.delete(row)
        else:
            row.client_id = primary

    for row in db.query(MoveProgress).filter(MoveProgress.client_id == client_id).all():
        existing = (
            db.query(MoveProgress)
            .filter(
                MoveProgress.client_id == primary,
                MoveProgress.line_id == row.line_id,
                MoveProgress.step_index == row.step_index,
            )
            .first()
        )
        if existing:
            existing.mastery = max(existing.mastery, row.mastery)
            existing.times_correct += row.times_correct
            existing.times_failed += row.times_failed
            db.delete(row)
        else:
            row.client_id = primary

    if profile.user_id is None:
        profile.user_id = get_or_create_user_for_client_id(
            db, primary, display_name=profile.display_name
        ).id
    db.commit()
    return primary
