"""Chessapp platform API — composes games, analysis, and insights packages."""

from __future__ import annotations

import os
import sys
from contextlib import asynccontextmanager
from pathlib import Path

# .../platform/packages/chessapp/api/main.py → platform root is parents[3]
_PLATFORM_ROOT = Path(__file__).resolve().parents[3]
_PACKAGES = _PLATFORM_ROOT / "packages"
if str(_PACKAGES) not in sys.path:
    sys.path.insert(0, str(_PACKAGES))

from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

load_dotenv(_PLATFORM_ROOT / ".env")

from chessapp.analysis.api.analyze import router as analysis_fen_router
from chessapp.analysis.api.positions import router as analysis_positions_router
from chessapp.analysis.api.connected_accounts import router as connected_accounts_router
from chessapp.analysis.api.games import router as analysis_games_router
from chessapp.analysis.api.opening_book import router as analysis_opening_router
from chessapp.analysis.api.pawn_structure import router as analysis_structure_router
from chessapp.analysis.api.runs import router as analysis_runs_router
from chessapp.analysis.api.themes import router as analysis_themes_router
from chessapp.analysis.api.chessgrammar_queue import router as chessgrammar_queue_router
from chessapp.analysis.services.chessgrammar_queue import start_worker as start_chessgrammar_queue_worker
from chessapp.analysis.services.chessgrammar_queue import stop_worker as stop_chessgrammar_queue_worker
from chessapp.analysis.services.game_insights.tasks import shutdown_game_processing_executor
from chessapp.analysis.services.stockfish_pool import init_stockfish_pool, shutdown_stockfish_pool
from chessapp.coach.router import router as coach_router
from chessapp.games.router import (
    games_library_legacy_router,
    games_library_router,
    router as games_router,
)
from chessapp.games.api.analysis_queue_v2 import router as analysis_queue_v2_router
from chessapp.insights.router import router as insights_router
from chessapp.prep.router import router as prep_router
from chessapp.study.router import router as study_router
from chessapp.shared.config import settings
from chessapp.shared.database import init_db


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    from chessapp.shared.database import SessionLocal
    from chessapp.study.seed import seed_from_json_if_empty

    db = SessionLocal()
    try:
        seed_from_json_if_empty(db)
    finally:
        db.close()

    if settings().stockfish_path:
        init_stockfish_pool()
    # Start ChessGrammar queue worker (rate-limited) so motif extraction can backfill.
    start_chessgrammar_queue_worker()
    yield
    stop_chessgrammar_queue_worker()
    shutdown_game_processing_executor()
    shutdown_stockfish_pool()


def create_app() -> FastAPI:
    app = FastAPI(
        title="Chessapp Platform API",
        version="0.1.0",
        description="Coach-first platform: study, prep, games, coach, analysis, insights",
        lifespan=lifespan,
    )
    cfg = settings()
    app.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.cors_origin_list(),
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(games_router, prefix="/api/games")
    app.include_router(games_library_router, prefix="/api/games")
    app.include_router(games_router, prefix="/api/profile")  # legacy platforms paths
    app.include_router(games_library_legacy_router, prefix="/api/profile")
    app.include_router(analysis_queue_v2_router)
    app.include_router(study_router)
    app.include_router(prep_router)
    app.include_router(coach_router, prefix="/api/coach")
    app.include_router(coach_router, prefix="/api/chat")  # legacy UI paths
    app.include_router(insights_router)
    # Legacy intelligence paths: /api/profile/intelligence/*
    from chessapp.insights import legacy_intelligence

    app.include_router(legacy_intelligence.router)
    app.include_router(analysis_fen_router)
    app.include_router(analysis_positions_router)
    app.include_router(analysis_games_router)
    app.include_router(analysis_runs_router)
    app.include_router(analysis_opening_router)
    app.include_router(analysis_structure_router)
    app.include_router(analysis_themes_router)
    app.include_router(chessgrammar_queue_router)
    app.include_router(connected_accounts_router)

    @app.get("/health")
    def health() -> dict[str, str]:
        out: dict[str, str] = {"status": "ok", "platform": "0.1.0"}
        try:
            from chessapp.agent.chat import DEFAULT_MODEL

            out["coach_model"] = DEFAULT_MODEL
        except Exception as exc:
            out["coach_model"] = f"unavailable ({exc})"
        return out

    @app.get("/")
    def root() -> dict[str, str]:
        return {"message": "Chessapp platform API", "docs": "/docs"}

    return app


app = create_app()


def run() -> None:
    import uvicorn

    port = int(os.environ.get("API_PORT", "8000"))
    uvicorn.run(
        "chessapp.api.main:app",
        host="127.0.0.1",
        port=port,
        reload=True,
        reload_dirs=[str(_PACKAGES / "chessapp")],
    )


if __name__ == "__main__":
    run()
