from __future__ import annotations

import os
import uuid
from pathlib import Path

import chess
from fastapi.testclient import TestClient

_PLATFORM_ROOT = Path(__file__).resolve().parents[1]
os.environ.setdefault("DATABASE_URL", f"sqlite:///{_PLATFORM_ROOT / 'data' / 'test_platform_phase2_complete.db'}")


def test_imported_game_detail_returns_200():
    from chessapp.api.main import app
    from chessapp.shared.database import SessionLocal
    from chessapp.shared.users import resolve_user_id
    from chessapp.games.models import ImportedGame

    cid = f"test-detail-{uuid.uuid4().hex[:8]}"
    db = SessionLocal()
    try:
        uid = resolve_user_id(db, cid)
        g = ImportedGame(
            client_id=cid,
            user_id=uid,
            source="chesscom",
            source_game_id=f"g-{uuid.uuid4().hex[:8]}",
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
        res = c.get(f"/api/games/{game_id}", params={"client_id": cid})
        assert res.status_code == 200
        body = res.json()
        assert body["id"] == game_id
        assert "analysis_run_id" in body
        assert "analysis_game_id" not in body


def test_positions_structure_endpoint():
    from chessapp.api.main import app

    fen = chess.STARTING_FEN
    with TestClient(app) as c:
        res = c.get(
            "/api/analysis/positions/structure",
            params={"position": fen},
        )
        assert res.status_code == 200
        body = res.json()
        assert body["fen"] == fen
        assert "structures" in body


def test_structure_enrichment_attaches_ids():
    from chessapp.analysis.services.structure_enrichment import enrich_game_position_structures

    fen = chess.STARTING_FEN
    positions = [{"ply_number": 0, "fen": fen}]
    enrich_game_position_structures(positions)
    assert "structure_ids" in positions[0]
    assert isinstance(positions[0]["structure_ids"], list)


def test_analysis_routes_include_positions_and_run_positions():
    from chessapp.api.main import app

    paths = {getattr(r, "path", "") for r in app.routes}
    assert "/api/analysis/positions" in paths
    assert "/api/analysis/runs/{run_id}/positions" in paths
