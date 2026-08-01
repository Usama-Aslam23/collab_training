"""add game_position_themes for ChessGrammar cache

Revision ID: e8f9a0b1c2d3
Revises: d7e8f9a0b1c2
Create Date: 2026-05-20

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "e8f9a0b1c2d3"
down_revision: Union[str, None] = "d7e8f9a0b1c2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _create_if_missing(table_name: str, create_fn) -> None:
    bind = op.get_bind()
    if table_name not in sa.inspect(bind).get_table_names():
        create_fn()


def upgrade() -> None:
    _create_if_missing(
        "game_position_themes",
        lambda: op.create_table(
            "game_position_themes",
            sa.Column("game_position_id", sa.Integer(), nullable=False),
            sa.Column("themes_json", sa.Text(), nullable=False),
            sa.Column("config_key", sa.String(length=255), nullable=False),
            sa.Column(
                "created_at",
                sa.DateTime(timezone=True),
                server_default=sa.text("now()"),
                nullable=False,
            ),
            sa.Column(
                "updated_at",
                sa.DateTime(timezone=True),
                server_default=sa.text("now()"),
                nullable=False,
            ),
            sa.ForeignKeyConstraint(
                ["game_position_id"],
                ["game_positions.id"],
                ondelete="CASCADE",
            ),
            sa.PrimaryKeyConstraint("game_position_id"),
        ),
    )


def downgrade() -> None:
    op.drop_table("game_position_themes")
