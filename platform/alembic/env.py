from __future__ import annotations

import sys
from logging.config import fileConfig
from pathlib import Path

from alembic import context
from sqlalchemy import engine_from_config, pool

_PLATFORM_ROOT = Path(__file__).resolve().parents[1]
_packages = _PLATFORM_ROOT / "packages"
if str(_packages) not in sys.path:
    sys.path.insert(0, str(_packages))

from chessapp.shared.config import settings  # noqa: E402
from chessapp.shared.database import Base  # noqa: E402

import chessapp.shared.models.user  # noqa: F401,E402
import chessapp.games.models  # noqa: F401,E402
import chessapp.analysis.models  # noqa: F401,E402

config = context.config
config.set_main_option("sqlalchemy.url", settings().database_url)

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata
# Legacy backend uses `alembic_version`; platform tracks its own history.
VERSION_TABLE = "platform_alembic_version"


def run_migrations_offline() -> None:
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        version_table=VERSION_TABLE,
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            version_table=VERSION_TABLE,
        )

        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
