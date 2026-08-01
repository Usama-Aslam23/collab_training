"""Canonical platform user — one row per study identity (linked via primary_client_id)."""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import DateTime, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from chessapp.shared.database import Base


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    email: Mapped[str | None] = mapped_column(String(255), nullable=True, unique=True, index=True)
    # Legacy analyzer `users.username` (NOT NULL on shared chess_app DB).
    username: Mapped[str | None] = mapped_column(String(100), nullable=True, index=True)
    display_name: Mapped[str] = mapped_column(String(128), default="")
    primary_client_id: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
