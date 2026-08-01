"""trainer core tables and imported_games analysis columns

Revision ID: b2c3d4e5f6a7
Revises: a1b2c3d4e5f6
Create Date: 2026-05-18

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "b2c3d4e5f6a7"
down_revision: Union[str, None] = "a1b2c3d4e5f6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _create_if_missing(table_name: str, create_fn) -> None:
    bind = op.get_bind()
    if table_name not in sa.inspect(bind).get_table_names():
        create_fn()


def upgrade() -> None:
    _create_if_missing("courses", lambda: op.create_table(
        "courses",
        sa.Column("id", sa.String(length=64), nullable=False),
        sa.Column("title", sa.String(length=256), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("side", sa.String(length=16), nullable=False),
        sa.Column("tags", sa.Text(), nullable=False),
        sa.Column("difficulty", sa.String(length=32), nullable=False),
        sa.Column("published", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    ))
    _create_if_missing("lines", lambda: op.create_table(
        "lines",
        sa.Column("id", sa.String(length=64), nullable=False),
        sa.Column("course_id", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=256), nullable=False),
        sa.Column("moves_san", sa.Text(), nullable=False),
        sa.Column("line_steps", sa.Text(), nullable=True),
        sa.Column("starting_fen", sa.String(length=128), nullable=True),
        sa.Column("sort_order", sa.Integer(), nullable=False),
        sa.Column("chapter", sa.String(length=128), nullable=False),
        sa.Column("default_learn_depth", sa.Integer(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["course_id"], ["courses.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    ))
    _create_if_missing("study_profiles", lambda: op.create_table(
        "study_profiles",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("display_name", sa.String(length=128), nullable=False),
        sa.Column("token", sa.String(length=64), nullable=False),
        sa.Column("primary_client_id", sa.String(length=64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    ))
    op.create_index("ix_study_profiles_token", "study_profiles", ["token"], unique=True)
    op.create_index("ix_study_profiles_primary_client_id", "study_profiles", ["primary_client_id"])

    _create_if_missing("study_settings", lambda: op.create_table(
        "study_settings",
        sa.Column("client_id", sa.String(length=64), nullable=False),
        sa.Column("daily_goal_plies", sa.Integer(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("client_id"),
    ))
    _create_if_missing("study_daily_logs", lambda: op.create_table(
        "study_daily_logs",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("client_id", sa.String(length=64), nullable=False),
        sa.Column("study_date", sa.Date(), nullable=False),
        sa.Column("plies_studied", sa.Integer(), nullable=False),
        sa.Column("lines_completed", sa.Integer(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("client_id", "study_date", name="uq_daily_client_date"),
    ))
    op.create_index("ix_study_daily_logs_client_id", "study_daily_logs", ["client_id"])
    op.create_index("ix_study_daily_logs_study_date", "study_daily_logs", ["study_date"])

    _create_if_missing("move_progress", lambda: op.create_table(
        "move_progress",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("client_id", sa.String(length=64), nullable=False),
        sa.Column("line_id", sa.String(length=64), nullable=False),
        sa.Column("step_index", sa.Integer(), nullable=False),
        sa.Column("mastery", sa.Float(), nullable=False),
        sa.Column("times_correct", sa.Integer(), nullable=False),
        sa.Column("times_failed", sa.Integer(), nullable=False),
        sa.Column("last_studied_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("next_review_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["line_id"], ["lines.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    ))
    op.create_index("ix_move_progress_client_id", "move_progress", ["client_id"])
    op.create_index("ix_move_progress_line_id", "move_progress", ["line_id"])
    op.create_index("ix_move_progress_step_index", "move_progress", ["step_index"])

    _create_if_missing("line_progress", lambda: op.create_table(
        "line_progress",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("client_id", sa.String(length=64), nullable=False),
        sa.Column("line_id", sa.String(length=64), nullable=False),
        sa.Column("mastery", sa.Float(), nullable=False),
        sa.Column("times_completed", sa.Integer(), nullable=False),
        sa.Column("times_failed", sa.Integer(), nullable=False),
        sa.Column("best_streak", sa.Integer(), nullable=False),
        sa.Column("current_streak", sa.Integer(), nullable=False),
        sa.Column("last_studied_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("next_review_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["line_id"], ["lines.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    ))
    op.create_index("ix_line_progress_client_id", "line_progress", ["client_id"])
    op.create_index("ix_line_progress_line_id", "line_progress", ["line_id"])

    bind = op.get_bind()
    insp = sa.inspect(bind)
    ig_cols = {c["name"] for c in insp.get_columns("imported_games")}
    if "analysis_game_id" not in ig_cols:
        op.add_column("imported_games", sa.Column("analysis_game_id", sa.Integer(), nullable=True))
        op.create_index("ix_imported_games_analysis_game_id", "imported_games", ["analysis_game_id"])
    if "analysis_complete" not in ig_cols:
        op.add_column(
            "imported_games",
            sa.Column("analysis_complete", sa.Boolean(), nullable=False, server_default=sa.false()),
        )
        op.create_index("ix_imported_games_analysis_complete", "imported_games", ["analysis_complete"])
    if "intelligence_snapshot" not in ig_cols:
        op.add_column("imported_games", sa.Column("intelligence_snapshot", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_table("line_progress")
    op.drop_table("move_progress")
    op.drop_table("study_daily_logs")
    op.drop_table("study_settings")
    op.drop_index("ix_study_profiles_primary_client_id", table_name="study_profiles")
    op.drop_index("ix_study_profiles_token", table_name="study_profiles")
    op.drop_table("study_profiles")
    op.drop_table("lines")
    op.drop_table("courses")
    op.drop_index("ix_imported_games_analysis_complete", table_name="imported_games")
    op.drop_column("imported_games", "intelligence_snapshot")
    op.drop_column("imported_games", "analysis_complete")
    op.drop_index("ix_imported_games_analysis_game_id", table_name="imported_games")
    op.drop_column("imported_games", "analysis_game_id")
