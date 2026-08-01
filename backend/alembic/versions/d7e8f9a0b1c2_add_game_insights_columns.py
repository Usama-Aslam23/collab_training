"""add game insights columns

Revision ID: d7e8f9a0b1c2
Revises: b3e8f1a2c9d0
Create Date: 2026-05-17

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "d7e8f9a0b1c2"
down_revision: Union[str, None] = "b3e8f1a2c9d0"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "games",
        sa.Column("insights_status", sa.String(length=32), nullable=False, server_default="pending"),
    )
    op.add_column("games", sa.Column("insights_json", sa.Text(), nullable=True))
    op.add_column("games", sa.Column("insights_error", sa.String(length=500), nullable=True))


def downgrade() -> None:
    op.drop_column("games", "insights_error")
    op.drop_column("games", "insights_json")
    op.drop_column("games", "insights_status")
