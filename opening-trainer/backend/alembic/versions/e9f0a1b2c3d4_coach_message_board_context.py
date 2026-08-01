"""coach message board_context

Revision ID: e9f0a1b2c3d4
Revises: c3d4e5f6a7b8
Create Date: 2026-05-21

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "e9f0a1b2c3d4"
down_revision: Union[str, None] = "d4e5f6a7b8c9"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _create_if_missing(table_name: str, column_name: str, add_fn) -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    if table_name not in insp.get_table_names():
        return
    if column_name not in {c["name"] for c in insp.get_columns(table_name)}:
        add_fn()


def upgrade() -> None:
    _create_if_missing(
        "coach_chat_messages",
        "board_context_json",
        lambda: op.add_column("coach_chat_messages", sa.Column("board_context_json", sa.Text(), nullable=True)),
    )


def downgrade() -> None:
    op.drop_column("coach_chat_messages", "board_context_json")
