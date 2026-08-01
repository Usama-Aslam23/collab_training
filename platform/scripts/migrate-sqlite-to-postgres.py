#!/usr/bin/env python3
"""
One-time copy of local platform SQLite data into Postgres (DATABASE_URL from .env).

Usage (from platform/):
  python scripts/migrate-sqlite-to-postgres.py
  python scripts/migrate-sqlite-to-postgres.py --sqlite ./data/platform.db --dry-run
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
if str(_ROOT / "packages") not in sys.path:
    sys.path.insert(0, str(_ROOT / "packages"))

from dotenv import load_dotenv

load_dotenv(_ROOT / ".env")

from sqlalchemy import MetaData, create_engine, inspect, select, text
from sqlalchemy.orm import Session

from chessapp.shared.config import settings


def _tables_in_order(metadata: MetaData, table_names: list[str]) -> list[str]:
    """Topological sort by FK dependencies (parents first)."""
    present = [t for t in table_names if t in metadata.tables]
    sorted_names = [t.name for t in metadata.sorted_tables if t.name in present]
    for name in present:
        if name not in sorted_names:
            sorted_names.append(name)
    return sorted_names


def _coerce_row(dest, table_name: str, row: dict) -> dict:
    out = dict(row)
    dest_cols = {c["name"] for c in inspect(dest).get_columns(table_name)}
    if table_name == "users" and "username" in dest_cols and not out.get("username"):
        out["username"] = (
            out.get("primary_client_id")
            or (out.get("email") or "").split("@", 1)[0]
            or f"user-{out.get('id', 'unknown')}"
        )
    for col in inspect(dest).get_columns(table_name):
        name = col["name"]
        if name not in out or out[name] is None:
            continue
        type_name = str(col["type"]).lower()
        if "bool" in type_name and isinstance(out[name], int):
            out[name] = bool(out[name])
    return out


def _copy_table(src, dest, table_name: str, *, dry_run: bool) -> int:
    if table_name not in inspect(src).get_table_names():
        return 0
    rows = src.execute(text(f'SELECT * FROM "{table_name}"')).mappings().all()
    if not rows:
        return 0
    if dry_run:
        print(f"  would copy {table_name}: {len(rows)} rows")
        return len(rows)

    dest_cols = {c["name"] for c in inspect(dest).get_columns(table_name)}
    for row in rows:
        payload = _coerce_row(dest, table_name, dict(row))
        if table_name == "users" and "username" in dest_cols and "username" not in payload:
            payload["username"] = payload.get("primary_client_id") or f"user-{payload.get('id')}"
        cols = [c for c in payload.keys() if c in dest_cols]
        col_list = ", ".join(f'"{c}"' for c in cols)
        placeholders = ", ".join(f":{c}" for c in cols)
        insert_sql = text(f'INSERT INTO "{table_name}" ({col_list}) VALUES ({placeholders})')
        dest.execute(insert_sql, {k: payload[k] for k in cols})
    return len(rows)


def _reset_sequences(dest, table_name: str) -> None:
    insp = inspect(dest)
    if table_name not in insp.get_table_names():
        return
    pk = insp.get_pk_constraint(table_name)
    if not pk or len(pk.get("constrained_columns") or []) != 1:
        return
    col = pk["constrained_columns"][0]
    max_id = dest.execute(text(f'SELECT MAX("{col}") FROM "{table_name}"')).scalar()
    if max_id is None:
        return
    dest.execute(
        text(
            "SELECT setval(pg_get_serial_sequence(:tbl, :col), :val, true)"
        ),
        {"tbl": table_name, "col": col, "val": int(max_id)},
    )


def _backfill_analysis_runs(dest: Session, *, dry_run: bool) -> int:
    from chessapp.analysis.models.analysis_run import AnalysisRun
    from chessapp.games.models import ImportedGame

    games = dest.execute(select(ImportedGame)).scalars().all()
    n = 0
    for g in games:
        if g.analysis_run_id or not g.analysis_game_id:
            continue
        if g.user_id is None:
            continue
        if dry_run:
            n += 1
            continue
        run = AnalysisRun(
            imported_game_id=g.id,
            user_id=int(g.user_id),
            analysis_game_id=g.analysis_game_id,
            status="complete" if g.analysis_complete else "pending",
            error=None,
        )
        dest.add(run)
        dest.flush()
        g.analysis_run_id = run.id
        n += 1
    return n


def main() -> int:
    parser = argparse.ArgumentParser(description="Copy platform SQLite → Postgres")
    parser.add_argument(
        "--sqlite",
        default=str(_ROOT / "data" / "platform.db"),
        help="Source SQLite file (default: platform/data/platform.db)",
    )
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument(
        "--force",
        action="store_true",
        help="Replace Postgres rows even if imported_games already exist",
    )
    parser.add_argument(
        "--games-only",
        action="store_true",
        help="Only migrate users, accounts, imported_games, and analysis tables",
    )
    args = parser.parse_args()

    sqlite_path = Path(args.sqlite)
    if not sqlite_path.is_file():
        print(f"SQLite file not found: {sqlite_path}", file=sys.stderr)
        return 1

    cfg = settings()
    dest_url = cfg.database_url
    if dest_url.startswith("sqlite"):
        print("DATABASE_URL is SQLite; set Postgres in platform/.env first.", file=sys.stderr)
        return 1

    src_url = f"sqlite:///{sqlite_path}"
    print(f"Source: {sqlite_path}")
    print(f"Dest:   {dest_url.split('@')[-1] if '@' in dest_url else dest_url}")

    src_engine = create_engine(src_url)
    dest_engine = create_engine(dest_url)

    games_only = [
        "users",
        "study_profiles",
        "platform_accounts",
        "games",
        "positions",
        "game_positions",
        "engine_analysis",
        "mistake_tags",
        "game_position_themes",
        "opening_cache",
        "imported_games",
    ]
    full = [
        *games_only,
        "study_settings",
        "study_daily_logs",
        "courses",
        "lines",
        "line_progress",
        "move_progress",
        "prep_lines",
        "prep_line_progress",
        "prep_move_progress",
        "coach_chat_sessions",
        "coach_chat_messages",
    ]
    want = games_only if args.games_only else full

    src_meta = MetaData()
    src_meta.reflect(bind=src_engine)
    if args.games_only:
        order = [t for t in want if t in inspect(src_engine).get_table_names()]
    else:
        order = _tables_in_order(src_meta, want)

    total = 0
    with src_engine.connect() as src_conn, dest_engine.begin() as dest_conn:
        if not args.dry_run and not args.force:
            existing = dest_conn.execute(
                text("SELECT COUNT(*) FROM imported_games")
            ).scalar()
            if existing and int(existing) > 0:
                print(
                    "Postgres already has imported_games; re-run with --force to replace.",
                    file=sys.stderr,
                )
                return 1
        if not args.dry_run and args.force:
            dest_tables = [
                t for t in order if t in inspect(dest_engine).get_table_names()
            ]
            if dest_tables:
                tbls = ", ".join(f'"{t}"' for t in reversed(dest_tables))
                dest_conn.execute(text(f"TRUNCATE TABLE {tbls} RESTART IDENTITY CASCADE"))
        for name in order:
            if name not in inspect(src_engine).get_table_names():
                continue
            n = _copy_table(src_conn, dest_conn, name, dry_run=args.dry_run)
            if n:
                print(f"{'[dry-run] ' if args.dry_run else ''}{name}: {n} rows")
                total += n

        if not args.dry_run:
            for name in order:
                try:
                    _reset_sequences(dest_conn, name)
                except Exception:
                    pass

    if not args.dry_run:
        with Session(dest_engine) as db:
            n = _backfill_analysis_runs(db, dry_run=False)
            db.commit()
            if n:
                print(f"analysis_runs backfill: {n} rows")

    print(f"Done. {'(dry-run) ' if args.dry_run else ''}Total rows copied: {total}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
