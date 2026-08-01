"""platform accounts and cached imported games

Revision ID: a1b2c3d4e5f6
Revises:
Create Date: 2026-05-16

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "a1b2c3d4e5f6"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    existing = set(sa.inspect(bind).get_table_names())
    if "platform_accounts" in existing and "imported_games" in existing:
        return

    op.create_table(
        "platform_accounts",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("client_id", sa.String(length=64), nullable=False),
        sa.Column("provider", sa.String(length=32), nullable=False),
        sa.Column("provider_username", sa.String(length=255), nullable=False),
        sa.Column("provider_user_id", sa.String(length=255), nullable=True),
        sa.Column("profile_url", sa.String(length=512), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("last_synced_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "client_id", "provider", "provider_username", name="uq_platform_client_provider_user"
        ),
    )
    op.create_index("ix_platform_accounts_client_id", "platform_accounts", ["client_id"])

    op.create_table(
        "imported_games",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("client_id", sa.String(length=64), nullable=False),
        sa.Column("platform_account_id", sa.Integer(), nullable=True),
        sa.Column("source", sa.String(length=32), nullable=False),
        sa.Column("source_game_id", sa.String(length=255), nullable=False),
        sa.Column("raw_pgn", sa.Text(), nullable=False),
        sa.Column("white_player", sa.String(length=255), nullable=False),
        sa.Column("black_player", sa.String(length=255), nullable=False),
        sa.Column("result", sa.String(length=20), nullable=False),
        sa.Column("opening_name", sa.String(length=255), nullable=True),
        sa.Column("time_class", sa.String(length=32), nullable=True),
        sa.Column("time_control", sa.String(length=64), nullable=True),
        sa.Column("played_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("cached_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["platform_account_id"], ["platform_accounts.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("client_id", "source", "source_game_id", name="uq_imported_game_source"),
    )
    op.create_index("ix_imported_games_client_id", "imported_games", ["client_id"])
    op.create_index("ix_imported_games_played_at", "imported_games", ["played_at"])
    op.create_index("ix_imported_games_time_class", "imported_games", ["time_class"])
    op.create_index("ix_imported_games_source", "imported_games", ["source"])


def downgrade() -> None:
    op.drop_table("imported_games")
    op.drop_table("platform_accounts")
