from __future__ import annotations

import os
import uuid
from pathlib import Path

from fastapi.testclient import TestClient

_PLATFORM_ROOT = Path(__file__).resolve().parents[1]
os.environ.setdefault("DATABASE_URL", f"sqlite:///{_PLATFORM_ROOT / 'data' / 'test_platform_phase2.db'}")


def test_games_routes_exist():
    from chessapp.api.main import app

    paths = {getattr(r, "path", "") for r in app.routes}
    assert "/api/games" in paths
    assert "/api/games/{game_id}" in paths
    assert "/api/games/{game_id}/analysis" in paths
    assert "/api/games/{game_id}/analyze" in paths


def test_imported_games_include_analysis_run_id_field():
    """
    We don't run Stockfish here; we only assert the schema includes analysis_run_id,
    so Phase 2 can link `imported_games` to `analysis_runs`.
    """
    from chessapp.api.main import app

    with TestClient(app) as c:
        # Ensure user exists so list call doesn't blow up on identity.
        c.get("/api/profile/user-id", params={"client_id": "test-client-phase2"})
        res = c.get("/api/games", params={"client_id": "test-client-phase2", "limit": 5})
        assert res.status_code == 200
        body = res.json()
        assert "games" in body
        # Empty list is fine; only schema matters.
        if body["games"]:
            g0 = body["games"][0]
            assert "analysis_run_id" in g0
            assert "analysis_game_id" not in g0


def test_analyze_returns_analysis_run_id():
    from chessapp.api.main import app
    from chessapp.shared.database import SessionLocal
    from chessapp.shared.users import resolve_user_id
    from chessapp.games.models import ImportedGame

    db = SessionLocal()
    try:
        uid = resolve_user_id(db, "test-client-analyze-run")
        g = ImportedGame(
            client_id="test-client-analyze-run",
            user_id=uid,
            source="chesscom",
            source_game_id=f"g-analyze-{uuid.uuid4().hex[:8]}",
            raw_pgn="[Event \"?\"]\n\n1. e4 e5 1/2-1/2",
            white_player="w",
            black_player="b",
            result="1/2-1/2",
        )
        db.add(g)
        db.commit()
        game_id = g.id
    finally:
        db.close()

    with TestClient(app) as c:
        res = c.post(
            f"/api/games/{game_id}/analyze",
            params={"client_id": "test-client-analyze-run"},
        )
        assert res.status_code == 200
        body = res.json()
        assert body["status"] == "running"
        assert body.get("analysis_run_id") is not None


def test_analysis_run_endpoint_roundtrip():
    from chessapp.api.main import app
    from chessapp.shared.database import SessionLocal
    from chessapp.shared.users import resolve_user_id
    from chessapp.games.models import ImportedGame
    from chessapp.analysis.models.analysis_run import AnalysisRun

    # Insert minimal imported_game + run.
    db = SessionLocal()
    try:
        uid = resolve_user_id(db, "test-client-phase2-run")
        g = ImportedGame(
            client_id="test-client-phase2-run",
            user_id=uid,
            source="chesscom",
            source_game_id=f"g1-{uuid.uuid4().hex[:8]}",
            raw_pgn="[Event \"?\"]\n\n1. e4 e5 1/2-1/2",
            white_player="w",
            black_player="b",
            result="1/2-1/2",
        )
        db.add(g)
        db.flush()
        run = AnalysisRun(
            imported_game_id=g.id,
            user_id=uid,
            analysis_game_id=None,
            status="pending",
            error=None,
        )
        db.add(run)
        db.flush()
        g.analysis_run_id = run.id
        db.commit()
        run_id = run.id
    finally:
        db.close()

    with TestClient(app) as c:
        res = c.get(f"/api/analysis/runs/{run_id}", params={"client_id": "test-client-phase2-run"})
        assert res.status_code == 200
        body = res.json()
        assert body["id"] == run_id
        assert body["status"] in ("pending", "processing", "complete", "failed")

