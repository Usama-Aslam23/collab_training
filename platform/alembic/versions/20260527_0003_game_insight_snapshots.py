"""Phase 3: game_insight_snapshots table.

Revision ID: 20260527_0003
Revises: 20260527_0002
Create Date: 2026-05-27
"""

from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect, text

revision: str = "20260527_0003"
down_revision: Union[str, None] = "20260527_0002"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _has_table(table: str) -> bool:
    return table in inspect(op.get_bind()).get_table_names()


def upgrade() -> None:
    if not _has_table("game_insight_snapshots"):
        op.create_table(
            "game_insight_snapshots",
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
                "analysis_run_id",
                sa.Integer(),
                sa.ForeignKey("analysis_runs.id", ondelete="SET NULL"),
                nullable=True,
            ),
            sa.Column("snapshot_json", sa.Text(), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        )
        op.create_index(
            "ix_game_insight_snapshots_imported_game_id",
            "game_insight_snapshots",
            ["imported_game_id"],
            unique=True,
        )
        op.create_index("ix_game_insight_snapshots_user_id", "game_insight_snapshots", ["user_id"])
        op.create_index(
            "ix_game_insight_snapshots_analysis_run_id",
            "game_insight_snapshots",
            ["analysis_run_id"],
        )

    if _has_table("imported_games") and _has_table("game_insight_snapshots"):
        bind = op.get_bind()
        bind.execute(
            text(
                """
                INSERT INTO game_insight_snapshots (
                    imported_game_id, user_id, analysis_run_id, snapshot_json, created_at, updated_at
                )
                SELECT
                    ig.id,
                    COALESCE(ig.user_id, 1),
                    ig.analysis_run_id,
                    ig.intelligence_snapshot,
                    COALESCE(ig.updated_at, ig.created_at, CURRENT_TIMESTAMP),
                    COALESCE(ig.updated_at, ig.created_at, CURRENT_TIMESTAMP)
                FROM imported_games ig
                WHERE ig.intelligence_snapshot IS NOT NULL
                  AND ig.intelligence_snapshot != ''
                  AND NOT EXISTS (
                    SELECT 1 FROM game_insight_snapshots gis
                    WHERE gis.imported_game_id = ig.id
                  )
                """
            )
        )


def downgrade() -> None:
    if _has_table("game_insight_snapshots"):
        op.drop_index("ix_game_insight_snapshots_analysis_run_id", table_name="game_insight_snapshots")
        op.drop_index("ix_game_insight_snapshots_user_id", table_name="game_insight_snapshots")
        op.drop_index(
            "ix_game_insight_snapshots_imported_game_id",
            table_name="game_insight_snapshots",
        )
        op.drop_table("game_insight_snapshots")
