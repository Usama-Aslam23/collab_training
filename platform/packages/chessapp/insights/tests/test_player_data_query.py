"""Tests for dynamic player data query API."""

from __future__ import annotations

import uuid

from chessapp.games.models import ImportedGame, PlatformAccount
from chessapp.insights.intelligence_snapshot import snapshot_to_json
from chessapp.insights.player_data_query import build_player_data_query


def test_build_player_data_query_opening_tree_and_slices() -> None:
    from chessapp.shared.database import SessionLocal
    from chessapp.shared.users import resolve_user_id

    cid = f"pdq-{uuid.uuid4().hex[:8]}"
    db = SessionLocal()
    try:
        uid = resolve_user_id(db, cid)
        acc = PlatformAccount(
            client_id=cid,
            provider="chesscom",
            provider_username="pdqhero",
        )
        db.add(acc)
        db.flush()

        for i, (opening, result) in enumerate(
            (
                ("Sicilian Defense: Dragon Variation", "1-0"),
                ("Sicilian Defense: Najdorf Variation", "0-1"),
                ("Queen's Gambit Declined", "1/2-1/2"),
            )
        ):
            g = ImportedGame(
                client_id=cid,
                user_id=uid,
                platform_account_id=acc.id,
                source="chesscom",
                source_game_id=f"pdq-{i}-{uuid.uuid4().hex[:6]}",
                raw_pgn="",
                white_player="pdqhero",
                black_player="opp",
                result=result,
                analysis_complete=True,
            )
            db.add(g)
            db.flush()
            snap = {
                "user_color": "white",
                "canonical_opening": {
                    "name": opening,
                    "eco": "B20",
                    "path": opening.split(": ") if ": " in opening else [opening],
                },
                "classified_opening": opening,
                "mistake_counts": {"blunder": 0, "mistake": 0, "inaccuracy": 0},
                "top_motifs": [{"motif": "fork", "count": 2}],
                "structures_reached": [{"structure_id": "dragon", "ply": 20, "moment": "critical"}],
            }
            g.intelligence_snapshot = snapshot_to_json(snap)
        db.commit()

        out = build_player_data_query(
            db,
            cid,
            {
                "filters": {},
                "limit": 50,
                "scope_label": "Last 50 analyzed game(s)",
                "split_by_color": True,
                "group_by": ["opening", "variation", "opening_tree", "structure"],
                "include": ["study_queue", "player_report"],
            },
        )
        assert out["query_version"] == 2
        assert out["spec_applied"]["scope_label"] == "Last 50 analyzed game(s)"
        assert "white" in out["slices"]
        matched = out["slices"]["white"]["games_matched"]
        assert matched == 3
        for row in out["slices"]["white"].get("by_variation") or []:
            assert int(row["games"]) <= matched
        assert "repertoire_by_color" in out
        assert "white" in out["repertoire_by_color"]
        assert "opening_tree" in out["repertoire_by_color"]["white"]
        white_slice = out["slices"]["white"]
        assert "missed_motifs" in white_slice
        assert "by_structure" in white_slice
        assert "coach_brief" in out
        assert out["coach_brief"].get("scope_label") == "Last 50 analyzed game(s)"
        assert "as_white" in out["coach_brief"]
        pr = out.get("player_report") or {}
        assert pr.get("games_with_snapshot") == 3
        assert "mistake_totals" not in pr
        tree = out["slices"]["white"].get("opening_tree") or []
        assert isinstance(tree, list)
        structures = out["slices"]["white"].get("by_structure") or []
        if structures:
            assert structures[0].get("record")
            assert structures[0].get("score_pct") is not None
    finally:
        db.close()


def test_opening_tree_variation_games_sum_to_root() -> None:
    from chessapp.shared.database import SessionLocal
    from chessapp.shared.users import resolve_user_id

    cid = f"pdq-sum-{uuid.uuid4().hex[:8]}"
    db = SessionLocal()
    try:
        uid = resolve_user_id(db, cid)
        acc = PlatformAccount(
            client_id=cid,
            provider="chesscom",
            provider_username="pdqsum",
        )
        db.add(acc)
        db.flush()

        openings = (
            ["Queen's Gambit Declined"] * 3
            + ["Queen's Gambit Declined: Modern Variation, Knight Defense"] * 2
            + ["Queen's Gambit Declined: Albin Countergambit"]
        )
        for i, opening in enumerate(openings):
            g = ImportedGame(
                client_id=cid,
                user_id=uid,
                platform_account_id=acc.id,
                source="chesscom",
                source_game_id=f"pdq-sum-{i}-{uuid.uuid4().hex[:6]}",
                raw_pgn="",
                white_player="pdqsum",
                black_player="opp",
                result="1-0",
                analysis_complete=True,
            )
            db.add(g)
            db.flush()
            from chessapp.insights.opening_hierarchy import build_canonical_opening

            canon = build_canonical_opening(opening, "D30")
            snap = {
                "user_color": "white",
                "canonical_opening": canon,
                "classified_opening": opening,
                "opening_hierarchy": canon["path"],
                "mistake_counts": {"blunder": 0, "mistake": 0, "inaccuracy": 0},
            }
            g.intelligence_snapshot = snapshot_to_json(snap)
        db.commit()

        out = build_player_data_query(
            db,
            cid,
            {
                "filters": {},
                "limit": 50,
                "min_games": 1,
                "group_by": ["opening_tree"],
                "include": [],
            },
        )
        tree = out["slices"]["all"]["opening_tree"]
        qgd = next(row for row in tree if row["opening"] == "Queen's Gambit Declined")
        child_games = sum(int(v["games"]) for v in qgd["variations"])
        assert child_games == int(qgd["games"])
        main_lines = [v for v in qgd["variations"] if v.get("is_main_line")]
        assert len(main_lines) == 1
        assert int(main_lines[0]["games"]) == 3
    finally:
        db.close()
