"""prep lines for chess prep feature

Revision ID: d4e5f6a7b8c9
Revises: c3d4e5f6a7b8
Create Date: 2026-05-21

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "d4e5f6a7b8c9"
down_revision: Union[str, None] = "c3d4e5f6a7b8"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _create_if_missing(table_name: str, create_fn) -> None:
    bind = op.get_bind()
    if table_name not in sa.inspect(bind).get_table_names():
        create_fn()


def upgrade() -> None:
    _create_if_missing("prep_lines", lambda: op.create_table(
        "prep_lines",
        sa.Column("id", sa.String(length=64), nullable=False),
        sa.Column("client_id", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=256), nullable=False),
        sa.Column("side", sa.String(length=16), nullable=False),
        sa.Column("line_steps", sa.Text(), nullable=False),
        sa.Column("starting_fen", sa.String(length=128), nullable=True),
        sa.Column("notes", sa.Text(), nullable=False),
        sa.Column("tags", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    ))
    op.create_index("ix_prep_lines_client_id", "prep_lines", ["client_id"], unique=False)

    _create_if_missing("prep_line_progress", lambda: op.create_table(
        "prep_line_progress",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("client_id", sa.String(length=64), nullable=False),
        sa.Column("prep_line_id", sa.String(length=64), nullable=False),
        sa.Column("mastery", sa.Float(), nullable=False),
        sa.Column("times_completed", sa.Integer(), nullable=False),
        sa.Column("times_failed", sa.Integer(), nullable=False),
        sa.Column("best_streak", sa.Integer(), nullable=False),
        sa.Column("current_streak", sa.Integer(), nullable=False),
        sa.Column("last_studied_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("next_review_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["prep_line_id"], ["prep_lines.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("client_id", "prep_line_id", name="uq_prep_line_progress"),
    ))
    op.create_index("ix_prep_line_progress_client_id", "prep_line_progress", ["client_id"], unique=False)
    op.create_index("ix_prep_line_progress_prep_line_id", "prep_line_progress", ["prep_line_id"], unique=False)

    _create_if_missing("prep_move_progress", lambda: op.create_table(
        "prep_move_progress",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("client_id", sa.String(length=64), nullable=False),
        sa.Column("prep_line_id", sa.String(length=64), nullable=False),
        sa.Column("step_index", sa.Integer(), nullable=False),
        sa.Column("mastery", sa.Float(), nullable=False),
        sa.Column("times_correct", sa.Integer(), nullable=False),
        sa.Column("times_failed", sa.Integer(), nullable=False),
        sa.Column("last_studied_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("next_review_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["prep_line_id"], ["prep_lines.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    ))
    op.create_index("ix_prep_move_progress_client_id", "prep_move_progress", ["client_id"], unique=False)
    op.create_index("ix_prep_move_progress_prep_line_id", "prep_move_progress", ["prep_line_id"], unique=False)


def downgrade() -> None:
    op.drop_table("prep_move_progress")
    op.drop_table("prep_line_progress")
    op.drop_table("prep_lines")
