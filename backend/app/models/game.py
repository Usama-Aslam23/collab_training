from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy import Index

from app.db.database import Base

if TYPE_CHECKING:
    from app.models.user import User
    from app.models.game_position import GamePosition


class Game(Base):
    __tablename__ = "games"
    __table_args__ = (
        Index("ix_games_user_id", "user_id"),
        Index("ix_games_source", "source"),
        Index("ix_games_source_game_id", "source_game_id"),
        Index("ix_games_user_id_played_at", "user_id", "played_at"),
        Index("ix_games_source_source_game_id", "source", "source_game_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    source: Mapped[str] = mapped_column(String(50), nullable=False)
    source_game_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    raw_pgn: Mapped[str] = mapped_column(Text, nullable=False)
    white_player: Mapped[str] = mapped_column(String(255), nullable=False)
    black_player: Mapped[str] = mapped_column(String(255), nullable=False)
    white_elo: Mapped[int | None] = mapped_column(Integer, nullable=True)
    black_elo: Mapped[int | None] = mapped_column(Integer, nullable=True)
    result: Mapped[str] = mapped_column(String(20), nullable=False)
    time_control: Mapped[str | None] = mapped_column(String(50), nullable=True)
    played_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    opening_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    termination: Mapped[str | None] = mapped_column(String(255), nullable=True)
    insights_status: Mapped[str] = mapped_column(String(32), default="pending", nullable=False)
    insights_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    insights_error: Mapped[str | None] = mapped_column(String(500), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    user: Mapped["User"] = relationship("User", back_populates="games")
    game_positions: Mapped[list["GamePosition"]] = relationship(
        "GamePosition", back_populates="game", cascade="all, delete-orphan"
    )
