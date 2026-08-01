"""DB-backed queue for ChessGrammar motif extraction (rate-limited external API)."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from chessapp.analysis.db.database import Base


class ChessGrammarQueueTask(Base):
    """
    One task corresponds to: compute themes for a specific game_position_id under a specific
    chessgrammar config_key (patterns/depth/with_sequence/min_confidence).
    """

    __tablename__ = "chessgrammar_queue_tasks"
    __table_args__ = (
        UniqueConstraint(
            "game_position_id",
            "config_key",
            name="uq_chessgrammar_queue_gamepos_cfg",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    game_position_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("game_positions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    fen: Mapped[str] = mapped_column(Text, nullable=False)
    config_key: Mapped[str] = mapped_column(String(255), nullable=False, index=True)

    status: Mapped[str] = mapped_column(String(24), nullable=False, default="pending", index=True)
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    next_attempt_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

