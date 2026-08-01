"""Resolve client_id → users.id for games, analysis, and sync."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from chessapp.shared.models.user import User


def get_or_create_user_for_client_id(
    db: Session,
    client_id: str,
    *,
    display_name: str | None = None,
) -> User:
    """One platform user per canonical client_id (study profile primary id)."""
    cid = client_id.strip()
    if not cid:
        raise ValueError("client_id is required")

    user = db.execute(select(User).where(User.primary_client_id == cid)).scalars().first()
    if user:
        if display_name and display_name.strip() and not user.display_name:
            user.display_name = display_name.strip()
        return user

    # Import here to avoid circular import at module load
    from chessapp.games.models import StudyProfile

    profile = (
        db.execute(select(StudyProfile).where(StudyProfile.primary_client_id == cid))
        .scalars()
        .first()
    )
    name = (display_name or (profile.display_name if profile else None) or "Student").strip()

    user = User(
        email=f"{cid[:48]}@clients.chessapp.local",
        username=cid[:100],
        display_name=name[:128],
        primary_client_id=cid,
    )
    db.add(user)
    db.flush()

    if profile and profile.user_id is None:
        profile.user_id = user.id

    return user


def resolve_user_id(db: Session, client_id: str, *, display_name: str | None = None) -> int:
    """Return users.id for this client_id, creating/linking a row if needed."""
    cid = client_id.strip()
    if not cid:
        raise ValueError("client_id is required")

    from chessapp.games.models import StudyProfile

    profile = (
        db.execute(select(StudyProfile).where(StudyProfile.primary_client_id == cid))
        .scalars()
        .first()
    )
    if profile and profile.user_id is not None:
        user = db.get(User, profile.user_id)
        if user is not None:
            if user.primary_client_id != cid:
                user.primary_client_id = cid
            return user.id

    user = get_or_create_user_for_client_id(db, cid, display_name=display_name)
    if profile and profile.user_id is None:
        profile.user_id = user.id
    return user.id
