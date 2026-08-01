from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, ForeignKey, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy import Index
from sqlalchemy.schema import UniqueConstraint

from chessapp.analysis.db.database import Base

if TYPE_CHECKING:
    from chessapp.analysis.models.game import Game
    from chessapp.analysis.models.game_position_theme import GamePositionTheme
    from chessapp.analysis.models.mistake_tag import MistakeTag
    from chessapp.analysis.models.position import Position


class GamePosition(Base):
    __tablename__ = "game_positions"
    __table_args__ = (
        UniqueConstraint("game_id", "ply_number", name="uq_game_positions_game_id_ply_number"),
        Index("ix_game_positions_game_id", "game_id"),
        Index("ix_game_positions_position_id", "position_id"),
        Index("ix_game_positions_position_id_game_id", "position_id", "game_id"),
        Index("ix_game_positions_game_id_ply_number", "game_id", "ply_number"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    game_id: Mapped[int] = mapped_column(ForeignKey("games.id", ondelete="CASCADE"), nullable=False)
    position_id: Mapped[int] = mapped_column(
        ForeignKey("positions.id", ondelete="CASCADE"), nullable=False
    )
    ply_number: Mapped[int] = mapped_column(Integer, nullable=False)
    move_uci: Mapped[str | None] = mapped_column(String(20), nullable=True)
    move_san: Mapped[str | None] = mapped_column(String(50), nullable=True)
    side_to_move: Mapped[str] = mapped_column(String(5), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    game: Mapped["Game"] = relationship("Game", back_populates="game_positions")
    position: Mapped["Position"] = relationship("Position", back_populates="game_positions")
    mistake_tags: Mapped[list["MistakeTag"]] = relationship(
        "MistakeTag", back_populates="game_position", cascade="all, delete-orphan"
    )
    position_themes: Mapped["GamePositionTheme | None"] = relationship(
        "GamePositionTheme",
        back_populates="game_position",
        uselist=False,
        cascade="all, delete-orphan",
    )
