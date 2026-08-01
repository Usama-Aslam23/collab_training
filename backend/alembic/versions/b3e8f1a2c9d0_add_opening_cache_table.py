"""add opening_cache table

Revision ID: b3e8f1a2c9d0
Revises: 70f1c021ace4
Create Date: 2026-04-29

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "b3e8f1a2c9d0"
down_revision: Union[str, Sequence[str], None] = "70f1c021ace4"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "opening_cache",
        sa.Column("cache_key", sa.String(length=128), nullable=False),
        sa.Column("provider", sa.String(length=32), nullable=False),
        sa.Column("payload_json", sa.Text(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("cache_key"),
    )
    op.create_index("ix_opening_cache_expires_at", "opening_cache", ["expires_at"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_opening_cache_expires_at", table_name="opening_cache")
    op.drop_table("opening_cache")
