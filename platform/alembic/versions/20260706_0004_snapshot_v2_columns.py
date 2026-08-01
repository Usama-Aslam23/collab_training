"""Snapshot v2: indexed query columns on game_insight_snapshots.

Revision ID: 20260706_0004
Revises: 20260527_0003
Create Date: 2026-07-06
"""

from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect

revision: str = "20260706_0004"
down_revision: Union[str, None] = "20260527_0003"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _has_table(table: str) -> bool:
    return table in inspect(op.get_bind()).get_table_names()


def _has_column(table: str, column: str) -> bool:
    if not _has_table(table):
        return False
    return column in {c["name"] for c in inspect(op.get_bind()).get_columns(table)}


def upgrade() -> None:
    if not _has_table("game_insight_snapshots"):
        return

    columns = [
        ("snapshot_version", sa.SmallInteger(), None),
        ("catalog_uci", sa.String(512), None),
        ("opening_family", sa.String(128), None),
        ("eco", sa.String(8), None),
        ("user_color", sa.String(8), None),
        ("opening_standing", sa.String(8), None),
        ("user_accuracy", sa.Float(), None),
        ("played_at", sa.DateTime(timezone=True), None),
        ("time_class", sa.String(32), None),
        ("source", sa.String(32), None),
    ]
    for name, col_type, default in columns:
        if not _has_column("game_insight_snapshots", name):
            op.add_column("game_insight_snapshots", sa.Column(name, col_type, nullable=True))

    bind = op.get_bind()
    inspector = inspect(bind)
    existing_indexes = {idx["name"] for idx in inspector.get_indexes("game_insight_snapshots")}

    if "ix_game_insight_snapshots_catalog_uci" not in existing_indexes:
        op.create_index(
            "ix_game_insight_snapshots_catalog_uci",
            "game_insight_snapshots",
            ["catalog_uci"],
        )
    if "ix_game_insight_snapshots_opening_family" not in existing_indexes:
        op.create_index(
            "ix_game_insight_snapshots_opening_family",
            "game_insight_snapshots",
            ["opening_family"],
        )
    if "ix_game_insight_snapshots_opening_standing" not in existing_indexes:
        op.create_index(
            "ix_game_insight_snapshots_opening_standing",
            "game_insight_snapshots",
            ["opening_standing"],
        )
    if "ix_gis_user_played_at" not in existing_indexes:
        op.create_index(
            "ix_gis_user_played_at",
            "game_insight_snapshots",
            ["user_id", "played_at"],
        )
    if "ix_gis_user_standing_color" not in existing_indexes:
        op.create_index(
            "ix_gis_user_standing_color",
            "game_insight_snapshots",
            ["user_id", "opening_standing", "user_color"],
        )


def downgrade() -> None:
    if not _has_table("game_insight_snapshots"):
        return

    for idx in (
        "ix_gis_user_standing_color",
        "ix_gis_user_played_at",
        "ix_game_insight_snapshots_opening_standing",
        "ix_game_insight_snapshots_opening_family",
        "ix_game_insight_snapshots_catalog_uci",
    ):
        try:
            op.drop_index(idx, table_name="game_insight_snapshots")
        except Exception:
            pass

    for col in (
        "source",
        "time_class",
        "played_at",
        "user_accuracy",
        "opening_standing",
        "user_color",
        "eco",
        "opening_family",
        "catalog_uci",
        "snapshot_version",
    ):
        if _has_column("game_insight_snapshots", col):
            op.drop_column("game_insight_snapshots", col)
