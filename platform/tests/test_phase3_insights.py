from __future__ import annotations

import os
import uuid
from pathlib import Path

from fastapi.testclient import TestClient

_PLATFORM_ROOT = Path(__file__).resolve().parents[1]
os.environ.setdefault(
    "DATABASE_URL", f"sqlite:///{_PLATFORM_ROOT / 'data' / 'test_platform_phase3.db'}"
)


def test_insights_routes_exist():
    from chessapp.api.main import app

    paths = {getattr(r, "path", "") for r in app.routes}
    assert "/api/insights/players/me/report" in paths
    assert "/api/insights/players/me/player-report" in paths
    assert "/api/insights/positions/brief" in paths
    assert "/api/insights/games/snapshots/{imported_game_id}" in paths
    assert "/api/insights/opening-theory/search" in paths


def test_position_brief_returns_summary():
    from chessapp.api.main import app
    import chess

    with TestClient(app) as c:
        res = c.post(
            "/api/insights/positions/brief",
            json={"fen": chess.STARTING_FEN, "include_theory": False},
        )
        assert res.status_code == 200
        body = res.json()
        assert "brief" in body
        assert "summary" in body["brief"]


def test_persist_and_load_snapshot():
    from chessapp.shared.database import SessionLocal
    from chessapp.shared.users import resolve_user_id
    from chessapp.games.models import ImportedGame
    from chessapp.insights.snapshot_service import load_snapshot, persist_game_snapshot
    from chessapp.insights.models.game_insight_snapshot import GameInsightSnapshot

    cid = f"p3-{uuid.uuid4().hex[:8]}"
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
            analysis_complete=True,
        )
        db.add(g)
        db.flush()
        detail = {
            "insights": {
                "opening": {"name": "King's Pawn", "eco": "B00"},
                "mistakes": {"blunders": 0, "mistakes": 1, "inaccuracies": 2},
                "tactical_motifs": {"top_motifs": []},
                "accuracy": {"white": 90, "black": 88},
            },
            "positions": [{"ply_number": 1, "move_san": "e4"}],
        }
        persist_game_snapshot(db, g, detail)
        db.commit()

        row = db.query(GameInsightSnapshot).filter_by(imported_game_id=g.id).one()
        assert row.snapshot_json
        loaded = load_snapshot(db, g)
        assert loaded is not None
        assert loaded.get("classified_opening") == "King's Pawn"
        assert loaded.get("canonical_opening", {}).get("name") == "King's Pawn"
        assert "structures_reached" in loaded
    finally:
        db.close()


def test_game_snapshot_api():
    from chessapp.api.main import app
    from chessapp.shared.database import SessionLocal
    from chessapp.shared.users import resolve_user_id
    from chessapp.games.models import ImportedGame
    from chessapp.insights.snapshot_service import persist_game_snapshot

    cid = f"p3-api-{uuid.uuid4().hex[:8]}"
    db = SessionLocal()
    try:
        uid = resolve_user_id(db, cid)
        g = ImportedGame(
            client_id=cid,
            user_id=uid,
            source="chesscom",
            source_game_id=f"g-{uuid.uuid4().hex[:8]}",
            raw_pgn="[Event \"?\"]\n\n1. d4 d5 1/2-1/2",
            white_player="w",
            black_player="b",
            result="1/2-1/2",
            analysis_complete=True,
        )
        db.add(g)
        db.flush()
        persist_game_snapshot(
            db,
            g,
            {
                "insights": {
                    "opening": {"name": "Queen's Pawn"},
                    "mistakes": {"blunders": 0, "mistakes": 0, "inaccuracies": 0},
                },
                "positions": [],
            },
        )
        db.commit()
        game_id = g.id
    finally:
        db.close()

    with TestClient(app) as c:
        res = c.get(
            f"/api/insights/games/snapshots/{game_id}",
            params={"client_id": cid},
        )
        assert res.status_code == 200
        assert res.json().get("classified_opening") == "Queen's Pawn"
