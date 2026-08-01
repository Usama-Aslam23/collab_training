#!/usr/bin/env python3
"""
Copy all opening-trainer data from SQLite to PostgreSQL.

Usage (from opening-trainer/backend):
  SQLITE_URL=sqlite:///./data/trainer.db \\
  DATABASE_URL=postgresql://chess_user:pass@localhost:5432/opening_trainer \\
  .venv/bin/python scripts/migrate_sqlite_to_postgres.py
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

from sqlalchemy import MetaData, create_engine, inspect, select, text
from sqlalchemy.engine import Engine

BACKEND_ROOT = Path(__file__).resolve().parent.parent
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.config import data_dir, database_url  # noqa: E402

# Copy order respects foreign keys.
TABLE_ORDER = [
    "courses",
    "lines",
    "study_profiles",
    "study_settings",
    "study_daily_logs",
    "platform_accounts",
    "imported_games",
    "move_progress",
    "line_progress",
]


def _sqlite_url() -> str:
    explicit = os.environ.get("SQLITE_URL", "").strip()
    if explicit:
        return explicit
    return f"sqlite:///{data_dir() / 'trainer.db'}"


SERIAL_PK_TABLES = {
    "study_daily_logs",
    "platform_accounts",
    "imported_games",
    "move_progress",
    "line_progress",
}


def _reset_sequences(engine: Engine, table: str, pk_col: str = "id") -> None:
    if engine.dialect.name != "postgresql":
        return
    if table not in SERIAL_PK_TABLES:
        return
    insp = inspect(engine)
    if table not in insp.get_table_names():
        return
    with engine.begin() as conn:
        row = conn.execute(
            text(f"SELECT COALESCE(MAX({pk_col}), 0) AS m FROM {table}")
        ).mappings().first()
        max_id = int(row["m"] or 0)
        if max_id <= 0:
            return
        conn.execute(
            text(
                "SELECT setval(pg_get_serial_sequence(:tbl, :col), :val, true)"
            ),
            {"tbl": table, "col": pk_col, "val": max_id},
        )


def copy_table(src: Engine, dst: Engine, table: str) -> int:
    src_meta = MetaData()
    src_meta.reflect(bind=src, only=[table])
    if table not in src_meta.tables:
        return 0
    src_table = src_meta.tables[table]

    dst_meta = MetaData()
    dst_meta.reflect(bind=dst, only=[table])
    if table not in dst_meta.tables:
        raise RuntimeError(f"Table {table} missing on destination — run alembic upgrade head first")
    dst_table = dst_meta.tables[table]

    with dst.begin() as dst_conn:
        dst_conn.execute(dst_table.delete())

    rows = 0
    with src.connect() as src_conn:
        result = src_conn.execute(select(src_table))
        batch: list[dict] = []
        for row in result.mappings():
            batch.append(dict(row))
            if len(batch) >= 200:
                with dst.begin() as dst_conn:
                    dst_conn.execute(dst_table.insert(), batch)
                rows += len(batch)
                batch = []
        if batch:
            with dst.begin() as dst_conn:
                dst_conn.execute(dst_table.insert(), batch)
            rows += len(batch)

    _reset_sequences(dst, table)
    return rows


def main() -> None:
    src_url = _sqlite_url()
    dst_url = os.environ.get("DATABASE_URL", database_url()).strip()
    if not dst_url.startswith("postgresql"):
        print("DATABASE_URL must be a PostgreSQL URL", file=sys.stderr)
        sys.exit(1)
    if src_url == dst_url:
        print("Source and destination URLs must differ", file=sys.stderr)
        sys.exit(1)

    src = create_engine(src_url, connect_args={"check_same_thread": False})
    dst = create_engine(dst_url, pool_pre_ping=True)

    print(f"Source:      {src_url}")
    print(f"Destination: {dst_url.split('@')[-1] if '@' in dst_url else dst_url}")
    total = 0
    for table in TABLE_ORDER:
        n = copy_table(src, dst, table)
        print(f"  {table}: {n} rows")
        total += n
    print(f"Done — {total} rows copied.")


if __name__ == "__main__":
    main()
