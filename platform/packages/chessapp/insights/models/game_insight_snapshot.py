"""Normalized per-game insight snapshots (Phase 3 + v2 index columns)."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, Float, ForeignKey, Integer, SmallInteger, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from chessapp.shared.database import Base


class GameInsightSnapshot(Base):
    __tablename__ = "game_insight_snapshots"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    imported_game_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("imported_games.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
        index=True,
    )
    user_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    analysis_run_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("analysis_runs.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    snapshot_json: Mapped[str] = mapped_column(Text, nullable=False)
    snapshot_version: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)
    catalog_uci: Mapped[str | None] = mapped_column(String(512), nullable=True, index=True)
    opening_family: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)
    eco: Mapped[str | None] = mapped_column(String(8), nullable=True)
    user_color: Mapped[str | None] = mapped_column(String(8), nullable=True)
    opening_standing: Mapped[str | None] = mapped_column(String(8), nullable=True, index=True)
    user_accuracy: Mapped[float | None] = mapped_column(Float, nullable=True)
    played_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    time_class: Mapped[str | None] = mapped_column(String(32), nullable=True)
    source: Mapped[str | None] = mapped_column(String(32), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )
