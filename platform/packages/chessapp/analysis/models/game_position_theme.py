from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, ForeignKey, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from chessapp.analysis.db.database import Base

if TYPE_CHECKING:
    from chessapp.analysis.models.game_position import GamePosition


class GamePositionTheme(Base):
    """Persisted ChessGrammar /extract results for a move in a game."""

    __tablename__ = "game_position_themes"

    game_position_id: Mapped[int] = mapped_column(
        ForeignKey("game_positions.id", ondelete="CASCADE"),
        primary_key=True,
    )
    themes_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    config_key: Mapped[str] = mapped_column(String(255), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    game_position: Mapped["GamePosition"] = relationship(
        "GamePosition", back_populates="position_themes"
    )
