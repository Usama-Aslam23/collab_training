#!/usr/bin/env python3
"""Rebuild snapshot v2 JSON and index columns for analyzed imported games."""

from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "packages"))
sys.path.insert(0, str(ROOT / "services" / "api"))

from sqlalchemy import select

from chessapp.games.models import ImportedGame
from chessapp.games.services.analysis_run_service import resolve_analysis_game_id
from chessapp.games.services.analysis_inprocess import fetch_game_detail
from chessapp.games.services.imported_game_snapshot import insights_complete
from chessapp.insights.snapshot_service import persist_game_snapshot
from chessapp.shared.database import SessionLocal


async def _detail_for_game(session, game: ImportedGame) -> dict | None:
    analysis_id = resolve_analysis_game_id(game, None)
    if not analysis_id:
        return None
    return await fetch_game_detail(int(analysis_id), fast=True, include_themes=False)


async def run_backfill(
    *,
    client_id: str | None,
    limit: int,
    dry_run: bool,
) -> int:
    db = SessionLocal()
    updated = 0
    skipped = 0
    errors = 0
    try:
        stmt = (
            select(ImportedGame)
            .where(ImportedGame.analysis_complete.is_(True))
            .order_by(ImportedGame.id.desc())
            .limit(limit)
        )
        if client_id:
            stmt = stmt.where(ImportedGame.client_id == client_id.strip())

        games = list(db.execute(stmt).scalars().all())
        for game in games:
            try:
                detail = await _detail_for_game(db, game)
                if not detail or not detail.get("insights"):
                    skipped += 1
                    continue
                if dry_run:
                    updated += 1
                    continue
                # Rebuild v2 snapshot from existing insights; recompute analysis_complete.
                persist_game_snapshot(db, game, detail)
                game.analysis_complete = insights_complete(detail)
                db.commit()
                updated += 1
            except Exception as exc:
                db.rollback()
                errors += 1
                print(f"game {game.id}: {exc}", file=sys.stderr)
    finally:
        db.close()

    print(f"updated={updated} skipped={skipped} errors={errors} dry_run={dry_run}")
    return 0 if errors == 0 else 1


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--client-id", default=None, help="Limit to one trainer client_id")
    parser.add_argument("--limit", type=int, default=500, help="Max games to process")
    parser.add_argument("--dry-run", action="store_true", help="Count eligible games only")
    args = parser.parse_args()
    return asyncio.run(
        run_backfill(client_id=args.client_id, limit=args.limit, dry_run=args.dry_run)
    )


if __name__ == "__main__":
    raise SystemExit(main())
