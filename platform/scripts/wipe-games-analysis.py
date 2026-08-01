#!/usr/bin/env python3
"""Delete all synced games and Stockfish/analysis data for a clean pipeline test.

Keeps: courses, lines, study progress, platform_accounts (linked usernames), users.

Also clears motif cache (game_position_themes, chessgrammar_queue_tasks) and
deduped positions/engine_analysis. Optional: --opening-cache to clear Lichess explorer cache.

Run from platform/ with venv active:
  PYTHONPATH=packages python scripts/wipe-games-analysis.py
  PYTHONPATH=packages python scripts/wipe-games-analysis.py --opening-cache
"""

from __future__ import annotations

import argparse
import sys

from sqlalchemy import delete, func, select, text

from chessapp.analysis.db.database import SessionLocal
from chessapp.shared.database import init_db
from chessapp.analysis.models.chessgrammar_queue_task import ChessGrammarQueueTask
from chessapp.analysis.models.engine_analysis import EngineAnalysis
from chessapp.analysis.models.game import Game
from chessapp.analysis.models.game_position_theme import GamePositionTheme
from chessapp.analysis.models.opening_cache import OpeningCache
from chessapp.analysis.models.position import Position
from chessapp.games.models import AnalysisJobItemV2, AnalysisJobV2, ImportedGame
from chessapp.insights.models.game_insight_snapshot import GameInsightSnapshot


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--opening-cache",
        action="store_true",
        help="Also delete opening_cache (Lichess explorer HTTP cache, not motifs).",
    )
    parser.add_argument(
        "--yes",
        action="store_true",
        help="Skip confirmation prompt.",
    )
    args = parser.parse_args(argv)

    init_db()
    db = SessionLocal()
    try:
        counts = {
            "imported_games": db.scalar(select(func.count()).select_from(ImportedGame)) or 0,
            "analysis_games": db.scalar(select(func.count()).select_from(Game)) or 0,
            "motif_rows": db.scalar(select(func.count()).select_from(GamePositionTheme)) or 0,
            "motif_queue": db.scalar(select(func.count()).select_from(ChessGrammarQueueTask)) or 0,
            "engine_analysis": db.scalar(select(func.count()).select_from(EngineAnalysis)) or 0,
            "positions": db.scalar(select(func.count()).select_from(Position)) or 0,
            "jobs_v2": db.scalar(select(func.count()).select_from(AnalysisJobV2)) or 0,
        }
        print("Will delete:")
        for k, v in counts.items():
            print(f"  {k}: {v}")
        if args.opening_cache:
            n = db.scalar(select(func.count()).select_from(OpeningCache)) or 0
            print(f"  opening_cache: {n}")

        if not args.yes:
            reply = input("Type 'yes' to continue: ").strip().lower()
            if reply != "yes":
                print("Aborted.")
                return 1

        db.execute(delete(AnalysisJobItemV2))
        db.execute(delete(AnalysisJobV2))
        db.execute(delete(GameInsightSnapshot))
        db.execute(delete(ImportedGame))
        db.execute(delete(Game))
        db.execute(delete(EngineAnalysis))
        db.execute(delete(GamePositionTheme))
        db.execute(delete(ChessGrammarQueueTask))
        db.execute(delete(Position))
        if args.opening_cache:
            db.execute(delete(OpeningCache))
        db.commit()
        print("Done. Sync games again, then run analysis from scratch.")
        return 0
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


if __name__ == "__main__":
    sys.exit(main())
