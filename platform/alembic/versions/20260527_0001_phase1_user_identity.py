"""Phase 1: platform user identity columns and game user_id links.

Revision ID: 20260527_0001
Revises:
Create Date: 2026-05-27

Safe on shared legacy chess_app Postgres: additive columns only.
"""

from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect

revision: str = "20260527_0001"
down_revision: Union[str, None] = None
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
    if _has_table("users"):
        if not _has_column("users", "display_name"):
            op.add_column(
                "users",
                sa.Column("display_name", sa.String(length=128), nullable=False, server_default=""),
            )
        if not _has_column("users", "primary_client_id"):
            op.add_column(
                "users",
                sa.Column("primary_client_id", sa.String(length=64), nullable=True),
            )
        if _has_column("users", "username"):
            op.execute("ALTER TABLE users ALTER COLUMN username SET DEFAULT ''")
            op.execute(
                """
                UPDATE users
                SET
                  display_name = COALESCE(NULLIF(display_name, ''), username),
                  primary_client_id = COALESCE(primary_client_id, username),
                  username = COALESCE(NULLIF(username, ''), primary_client_id, '')
                WHERE username IS NULL OR username = ''
                """
            )
        op.execute(
            "CREATE UNIQUE INDEX IF NOT EXISTS ix_users_primary_client_id "
            "ON users (primary_client_id)"
        )

    if _has_table("imported_games") and not _has_column("imported_games", "user_id"):
        op.add_column("imported_games", sa.Column("user_id", sa.Integer(), nullable=True))
        op.create_index("ix_imported_games_user_id", "imported_games", ["user_id"], unique=False)

    if _has_table("study_profiles") and not _has_column("study_profiles", "user_id"):
        op.add_column("study_profiles", sa.Column("user_id", sa.Integer(), nullable=True))
        op.create_index("ix_study_profiles_user_id", "study_profiles", ["user_id"], unique=False)


def downgrade() -> None:
    if _has_table("study_profiles") and _has_column("study_profiles", "user_id"):
        op.drop_index("ix_study_profiles_user_id", table_name="study_profiles")
        op.drop_column("study_profiles", "user_id")

    if _has_table("imported_games") and _has_column("imported_games", "user_id"):
        op.drop_index("ix_imported_games_user_id", table_name="imported_games")
        op.drop_column("imported_games", "user_id")

    if _has_table("users"):
        if _has_column("users", "primary_client_id"):
            op.execute("DROP INDEX IF EXISTS ix_users_primary_client_id")
            op.drop_column("users", "primary_client_id")
        if _has_column("users", "display_name"):
            op.drop_column("users", "display_name")
