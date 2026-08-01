from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy import Index

from chessapp.analysis.db.database import Base

if TYPE_CHECKING:
    from chessapp.analysis.models.game_position import GamePosition


class MistakeTag(Base):
    __tablename__ = "mistake_tags"
    __table_args__ = (
        Index("ix_mistake_tags_game_position_id", "game_position_id"),
        Index("ix_mistake_tags_tag_type", "tag_type"),
        Index("ix_mistake_tags_tag_type_game_position_id", "tag_type", "game_position_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    game_position_id: Mapped[int] = mapped_column(
        ForeignKey("game_positions.id", ondelete="CASCADE"), nullable=False
    )
    tag_type: Mapped[str] = mapped_column(String(50), nullable=False)
    score: Mapped[int | None] = mapped_column(Integer, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    game_position: Mapped["GamePosition"] = relationship(
        "GamePosition", back_populates="mistake_tags"
    )
