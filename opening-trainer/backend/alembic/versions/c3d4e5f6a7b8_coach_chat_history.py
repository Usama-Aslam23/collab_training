"""coach chat sessions and messages

Revision ID: c3d4e5f6a7b8
Revises: b2c3d4e5f6a7
Create Date: 2026-05-18

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "c3d4e5f6a7b8"
down_revision: Union[str, None] = "b2c3d4e5f6a7"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _create_if_missing(table_name: str, create_fn) -> None:
    bind = op.get_bind()
    if table_name not in sa.inspect(bind).get_table_names():
        create_fn()


def upgrade() -> None:
    _create_if_missing("coach_chat_sessions", lambda: op.create_table(
        "coach_chat_sessions",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("client_id", sa.String(length=64), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    ))
    op.create_index("ix_coach_chat_sessions_client_id", "coach_chat_sessions", ["client_id"], unique=False)
    op.create_index("ix_coach_chat_sessions_updated_at", "coach_chat_sessions", ["updated_at"], unique=False)

    _create_if_missing("coach_chat_messages", lambda: op.create_table(
        "coach_chat_messages",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("session_id", sa.String(length=36), nullable=False),
        sa.Column("role", sa.String(length=16), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("boards_json", sa.Text(), nullable=True),
        sa.Column("tool_calls_json", sa.Text(), nullable=True),
        sa.Column("sort_order", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["session_id"], ["coach_chat_sessions.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    ))
    op.create_index("ix_coach_chat_messages_session_id", "coach_chat_messages", ["session_id"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_coach_chat_messages_session_id", table_name="coach_chat_messages")
    op.drop_table("coach_chat_messages")
    op.drop_index("ix_coach_chat_sessions_updated_at", table_name="coach_chat_sessions")
    op.drop_index("ix_coach_chat_sessions_client_id", table_name="coach_chat_sessions")
    op.drop_table("coach_chat_sessions")
