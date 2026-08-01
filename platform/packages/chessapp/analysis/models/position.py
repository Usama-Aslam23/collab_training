from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy import Index
from sqlalchemy.schema import UniqueConstraint

from chessapp.analysis.db.database import Base

if TYPE_CHECKING:
    from chessapp.analysis.models.engine_analysis import EngineAnalysis
    from chessapp.analysis.models.game_position import GamePosition
    from chessapp.analysis.models.position_import import PositionImport


class Position(Base):
    __tablename__ = "positions"
    __table_args__ = (
        UniqueConstraint("fen_key", name="uq_positions_fen_key"),
        Index("ix_positions_position_hash", "position_hash"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    fen_key: Mapped[str] = mapped_column(Text, nullable=False)
    fen_full: Mapped[str | None] = mapped_column(Text, nullable=True)
    position_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    game_positions: Mapped[list["GamePosition"]] = relationship(
        "GamePosition", back_populates="position"
    )
    engine_analyses: Mapped[list["EngineAnalysis"]] = relationship(
        "EngineAnalysis", back_populates="position", cascade="all, delete-orphan"
    )
    position_imports: Mapped[list["PositionImport"]] = relationship(
        "PositionImport", back_populates="position", cascade="all, delete-orphan"
    )
