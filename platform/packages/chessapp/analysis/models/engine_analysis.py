from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy import Index
from sqlalchemy.schema import UniqueConstraint

from chessapp.analysis.db.database import Base

if TYPE_CHECKING:
    from chessapp.analysis.models.position import Position


class EngineAnalysis(Base):
    __tablename__ = "engine_analysis"
    __table_args__ = (
        UniqueConstraint(
            "position_id", "depth", "analysis_version", name="uq_engine_analysis_position_depth_version"
        ),
        Index("ix_engine_analysis_position_id", "position_id"),
        Index("ix_engine_analysis_position_id_depth", "position_id", "depth"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    position_id: Mapped[int] = mapped_column(
        ForeignKey("positions.id", ondelete="CASCADE"), nullable=False
    )
    depth: Mapped[int] = mapped_column(Integer, nullable=False)
    eval_cp: Mapped[int | None] = mapped_column(Integer, nullable=True)
    mate_score: Mapped[int | None] = mapped_column(Integer, nullable=True)
    best_move_uci: Mapped[str | None] = mapped_column(String(20), nullable=True)
    best_move_san: Mapped[str | None] = mapped_column(String(50), nullable=True)
    principal_variation: Mapped[str | None] = mapped_column(Text, nullable=True)
    analysis_version: Mapped[str | None] = mapped_column(String(100), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    position: Mapped["Position"] = relationship("Position", back_populates="engine_analyses")
