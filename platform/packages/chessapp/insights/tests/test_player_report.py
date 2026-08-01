"""Phase 3: snapshot extensions and player report aggregation."""

from __future__ import annotations

import uuid

import chess

from chessapp.insights.intelligence_snapshot import build_snapshot
from chessapp.insights.snapshot_structures import collect_structures_reached
from chessapp.insights.snapshot_user import resolve_user_color
from chessapp.games.models import ImportedGame, PlatformAccount


def test_collect_structures_reached_enriches_positions() -> None:
    board = chess.Board()
    board.push_san("e4")
    board.push_san("c5")
    positions = [
        {"ply_number": 0, "fen": chess.STARTING_FEN},
        {"ply_number": 1, "fen": chess.STARTING_FEN},
        {"ply_number": 2, "fen": board.fen()},
    ]
    reached = collect_structures_reached(
        positions,
        book_exit_ply=2,
        critical_plies=[{"ply": 2, "tag": "mistake"}],
    )
    assert isinstance(reached, list)


def test_build_snapshot_includes_phase3_fields() -> None:
    g = ImportedGame(
        client_id="c1",
        source="chesscom",
        source_game_id="x",
        raw_pgn="",
        white_player="alice",
        black_player="bob",
        result="1-0",
        opening_name="Sicilian",
    )
    detail = {
        "insights": {
            "opening": {"name": "Sicilian Defense", "eco": "B20"},
            "mistakes": {"blunders": 1, "mistakes": 0, "inaccuracies": 0},
            "tactical_motifs": {"top_motifs": []},
            "phases": {
                "opening_end_move": 12,
                "endgame_start_move": None,
                "segments": [
                    {"phase": "opening", "from_move": 1, "to_move": 12},
                    {"phase": "middlegame", "from_move": 13, "to_move": 40},
                ],
            },
        },
        "positions": [
            {"ply_number": 1, "move_san": "e4", "tag_type": "blunder", "phase": "opening"},
        ],
    }
    snap = build_snapshot(g, detail, user_color="white")
    assert snap["user_color"] == "white"
    assert snap["canonical_opening"]["name"] == "Sicilian Defense"
    assert "structures_reached" in snap
    assert "phase_mistakes" in snap
    assert snap.get("snapshot_version") == 2
    assert "phases" in snap
    assert "phase_evals" in snap
    assert "accuracy_by_phase" in snap


def test_resolve_user_color_from_platform_account() -> None:
    from chessapp.shared.database import SessionLocal

    cid = f"uc-{uuid.uuid4().hex[:8]}"
    db = SessionLocal()
    try:
        from chessapp.shared.users import resolve_user_id

        uid = resolve_user_id(db, cid)
        acc = PlatformAccount(
            client_id=cid,
            provider="lichess",
            provider_username="TestPlayer99",
        )
        db.add(acc)
        db.flush()
        g = ImportedGame(
            client_id=cid,
            user_id=uid,
            platform_account_id=acc.id,
            source="lichess",
            source_game_id=f"g-{uuid.uuid4().hex[:8]}",
            raw_pgn="",
            white_player="TestPlayer99",
            black_player="opponent",
            result="1-0",
            analysis_complete=True,
        )
        db.add(g)
        db.flush()
        assert resolve_user_color(db, g) == "white"
    finally:
        db.close()


def test_structures_habits_include_record_and_score() -> None:
    from chessapp.shared.database import SessionLocal
    from chessapp.shared.users import resolve_user_id
    from chessapp.insights.player_report import build_player_report
    from chessapp.insights.intelligence_snapshot import snapshot_to_json

    cid = f"st-{uuid.uuid4().hex[:8]}"
    db = SessionLocal()
    try:
        uid = resolve_user_id(db, cid)
        acc = PlatformAccount(
            client_id=cid,
            provider="chesscom",
            provider_username="structhero",
        )
        db.add(acc)
        db.flush()
        results = ("1-0", "1-0", "0-1")
        for i, result in enumerate(results):
            g = ImportedGame(
                client_id=cid,
                user_id=uid,
                platform_account_id=acc.id,
                source="chesscom",
                source_game_id=f"st-{i}-{uuid.uuid4().hex[:6]}",
                raw_pgn="",
                white_player="structhero",
                black_player="opp",
                result=result,
                analysis_complete=True,
            )
            db.add(g)
            db.flush()
            snap = {
                "user_color": "white",
                "structures_reached": [{"structure_id": "dragon", "ply": 20, "moment": "critical"}],
                "mistake_counts": {"blunder": 0, "mistake": 0, "inaccuracy": 0},
            }
            g.intelligence_snapshot = snapshot_to_json(snap)
        db.commit()

        report = build_player_report(db, cid, limit=10)
        habits = report["structures_habits"]
        assert len(habits) == 1
        row = habits[0]
        assert row["structure_id"] == "dragon"
        assert row["name"] == "The Dragon Formation"
        assert row["games"] == 3
        assert row["record"] == {"win": 2, "draw": 0, "loss": 1}
        assert row["score_pct"] == 66.7
    finally:
        db.close()


def test_build_player_report_aggregates() -> None:
    from chessapp.shared.database import SessionLocal
    from chessapp.shared.users import resolve_user_id
    from chessapp.insights.snapshot_service import persist_game_snapshot
    from chessapp.insights.player_report import build_player_report

    cid = f"pr-{uuid.uuid4().hex[:8]}"
    db = SessionLocal()
    try:
        uid = resolve_user_id(db, cid)
        for i, opening in enumerate(("King's Pawn", "King's Pawn", "Queen's Gambit")):
            g = ImportedGame(
                client_id=cid,
                user_id=uid,
                source="chesscom",
                source_game_id=f"g-{i}-{uuid.uuid4().hex[:6]}",
                raw_pgn="",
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
                        "opening": {"name": opening, "eco": "B00"},
                        "mistakes": {"blunders": 0, "mistakes": 1, "inaccuracies": 0},
                        "tactical_motifs": {"top_motifs": [{"motif": "fork", "count": 1}]},
                    },
                    "positions": [{"ply_number": 1}],
                },
            )
        db.commit()
        report = build_player_report(db, cid, limit=10)
        assert report["games_with_snapshot"] == 3
        assert report["report_version"] == 1
        assert len(report["top_openings"]) >= 1
        assert report["mistake_totals"]["mistake"] >= 3
    finally:
        db.close()


def test_build_performance_query_filters_and_ranks() -> None:
    from chessapp.shared.database import SessionLocal
    from chessapp.shared.users import resolve_user_id
    from chessapp.insights.snapshot_service import persist_game_snapshot
    from chessapp.insights.performance_query import build_performance_query

    cid = f"pq-{uuid.uuid4().hex[:8]}"
    db = SessionLocal()
    try:
        uid = resolve_user_id(db, cid)
        acc = PlatformAccount(
            client_id=cid,
            provider="chesscom",
            provider_username="hero",
        )
        db.add(acc)
        db.flush()
        # 3 white wins in the Sicilian (rapid), 3 white losses in QGD (blitz)
        specs = [
            ("Sicilian Defense", "B20", "1-0", "rapid", 95.0),
            ("Sicilian Defense", "B20", "1-0", "rapid", 92.0),
            ("Sicilian Defense", "B20", "1-0", "rapid", 90.0),
            ("Queen's Gambit Declined", "D30", "0-1", "blitz", 70.0),
            ("Queen's Gambit Declined", "D30", "0-1", "blitz", 65.0),
            ("Queen's Gambit Declined", "D30", "0-1", "blitz", 60.0),
        ]
        for i, (opening, eco, result, tc, acc_val) in enumerate(specs):
            g = ImportedGame(
                client_id=cid,
                user_id=uid,
                platform_account_id=acc.id,
                source="chesscom",
                source_game_id=f"pq-{i}-{uuid.uuid4().hex[:6]}",
                raw_pgn="",
                white_player="hero",
                black_player="villain",
                result=result,
                time_class=tc,
                analysis_complete=True,
            )
            db.add(g)
            db.flush()
            persist_game_snapshot(
                db,
                g,
                {
                    "insights": {
                        "opening": {"name": opening, "eco": eco},
                        "mistakes": {"blunders": 0, "mistakes": 1, "inaccuracies": 2},
                        "tactical_motifs": {"top_motifs": []},
                        "accuracy": {"white": acc_val, "black": 50.0, "overall": acc_val},
                    },
                    "positions": [{"ply_number": 1}],
                },
            )
        db.commit()

        full = build_performance_query(db, cid, min_games=3)
        assert full["games_matched"] == 6
        assert full["overall"]["games"] == 6
        assert full["overall"]["record"] == {"win": 3, "draw": 0, "loss": 3}
        # Sicilian (100%) should rank as a strength, QGD (0%) as a weakness
        strength_labels = [s["label"].lower() for s in full["strengths"]["openings"]]
        weakness_labels = [w["label"].lower() for w in full["weaknesses"]["openings"]]
        assert any("sicilian" in s for s in strength_labels)
        assert any("queen's gambit" in w for w in weakness_labels)

        # Filter by opening substring
        sicilian = build_performance_query(db, cid, opening="sicilian", min_games=3)
        assert sicilian["games_matched"] == 3
        assert sicilian["overall"]["score_pct"] == 100.0
        assert all("sicilian" in r["opening"].lower() for r in sicilian["by_opening"])

        # Filter by time_class
        blitz = build_performance_query(db, cid, time_class="blitz")
        assert blitz["games_matched"] == 3
        assert "blitz" in blitz["by_time_class"]

        # Filter by color
        white_only = build_performance_query(db, cid, color="white")
        assert white_only["games_matched"] == 6
        black_only = build_performance_query(db, cid, color="black")
        assert black_only["games_matched"] == 0
    finally:
        db.close()
