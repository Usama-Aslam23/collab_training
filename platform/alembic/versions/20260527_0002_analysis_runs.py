"""Phase 2: analysis_runs + imported_games.analysis_run_id.

Revision ID: 20260527_0002
Revises: 20260527_0001
Create Date: 2026-05-27
"""

from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect

revision: str = "20260527_0002"
down_revision: Union[str, None] = "20260527_0001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _has_column(table: str, column: str) -> bool:
    bind = op.get_bind()
    insp = inspect(bind)
    if table not in insp.get_table_names():
        return False
    return column in {c["name"] for c in insp.get_columns(table)}


def _has_table(table: str) -> bool:
    bind = op.get_bind()
    return table in inspect(bind).get_table_names()


def upgrade() -> None:
    if not _has_table("analysis_runs"):
        op.create_table(
            "analysis_runs",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column(
                "imported_game_id",
                sa.Integer(),
                sa.ForeignKey("imported_games.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column(
                "user_id",
                sa.Integer(),
                sa.ForeignKey("users.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column(
                "analysis_game_id",
                sa.Integer(),
                sa.ForeignKey("games.id", ondelete="SET NULL"),
                nullable=True,
            ),
            sa.Column("status", sa.String(length=32), nullable=False, server_default="pending"),
            sa.Column("error", sa.Text(), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        )
        op.create_index("ix_analysis_runs_imported_game_id", "analysis_runs", ["imported_game_id"])
        op.create_index("ix_analysis_runs_user_id", "analysis_runs", ["user_id"])
        op.create_index("ix_analysis_runs_analysis_game_id", "analysis_runs", ["analysis_game_id"])

    if _has_table("imported_games") and not _has_column("imported_games", "analysis_run_id"):
        op.add_column("imported_games", sa.Column("analysis_run_id", sa.Integer(), nullable=True))
        op.create_index("ix_imported_games_analysis_run_id", "imported_games", ["analysis_run_id"])

    # Backfill: if imported_games already has analysis_game_id, create a run row.
    if _has_table("imported_games") and _has_column("imported_games", "analysis_game_id"):
        op.execute(
            """
            INSERT INTO analysis_runs (imported_game_id, user_id, analysis_game_id, status, error, created_at, updated_at)
            SELECT ig.id, ig.user_id, ig.analysis_game_id, 'complete', NULL, NOW(), NOW()
            FROM imported_games ig
            WHERE ig.analysis_game_id IS NOT NULL
              AND ig.user_id IS NOT NULL
              AND (ig.analysis_run_id IS NULL OR ig.analysis_run_id = 0)
            """
        )
        op.execute(
            """
            UPDATE imported_games ig
            SET analysis_run_id = ar.id
            FROM analysis_runs ar
            WHERE ar.imported_game_id = ig.id
              AND ig.analysis_run_id IS NULL
            """
        )


def downgrade() -> None:
    if _has_table("imported_games") and _has_column("imported_games", "analysis_run_id"):
        op.drop_index("ix_imported_games_analysis_run_id", table_name="imported_games")
        op.drop_column("imported_games", "analysis_run_id")
    if _has_table("analysis_runs"):
        op.drop_index("ix_analysis_runs_analysis_game_id", table_name="analysis_runs")
        op.drop_index("ix_analysis_runs_user_id", table_name="analysis_runs")
        op.drop_index("ix_analysis_runs_imported_game_id", table_name="analysis_runs")
        op.drop_table("analysis_runs")

