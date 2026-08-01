from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, ForeignKey, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy import Index

from app.db.database import Base

if TYPE_CHECKING:
    from app.models.position import Position
    from app.models.user import User


class PositionImport(Base):
    __tablename__ = "position_imports"
    __table_args__ = (
        Index("ix_position_imports_user_id", "user_id"),
        Index("ix_position_imports_position_id", "position_id"),
        Index("ix_position_imports_user_id_created_at", "user_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    position_id: Mapped[int] = mapped_column(
        ForeignKey("positions.id", ondelete="CASCADE"), nullable=False
    )
    input_type: Mapped[str] = mapped_column(String(50), nullable=False)
    raw_input: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    user: Mapped["User"] = relationship("User", back_populates="position_imports")
    position: Mapped["Position"] = relationship("Position", back_populates="position_imports")
