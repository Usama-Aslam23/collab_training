"""Tests for snapshot v2 contract and index field extraction."""

from __future__ import annotations

from chessapp.games.models import ImportedGame
from chessapp.insights.intelligence_snapshot import (
    SNAPSHOT_VERSION,
    build_snapshot,
    extract_index_fields,
    extract_opening_family,
)


def test_build_snapshot_v2_shape() -> None:
    game = ImportedGame(
        client_id="c1",
        source="chesscom",
        source_game_id="x",
        raw_pgn="",
        white_player="alice",
        black_player="bob",
        result="0-1",
        opening_name="English Opening",
        time_class="rapid",
    )
    detail = {
        "insights": {
            "opening": {
                "name": "English Opening: Symmetrical",
                "eco": "A30",
                "catalog_uci": "c2c4 c7c5",
            },
            "mistakes": {"blunders": 0, "mistakes": 1, "inaccuracies": 2},
            "tactical_motifs": {"top_motifs": []},
            "accuracy": {"white": 85.0, "black": 90.0, "overall": 87.5},
            "phases": {
                "opening_end_move": 8,
                "opening_end_eval_cp": 25,
                "middlegame_start_move": 9,
                "endgame_start_move": None,
                "segments": [
                    {"phase": "opening", "from_move": 1, "to_move": 8},
                    {"phase": "middlegame", "from_move": 9, "to_move": 30},
                ],
            },
        },
        "positions": [
            {"ply_number": 0, "fen": "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1", "eval_cp": 20},
            *[
                {
                    "ply_number": ply,
                    "fen": "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq - 0 1",
                    "eval_cp": 25,
                    "move_uci": "e2e4",
                    "best_move_uci": "e2e4",
                }
                for ply in range(1, 17)
            ],
        ],
    }
    snap = build_snapshot(game, detail, user_color="black")
    assert snap["snapshot_version"] == SNAPSHOT_VERSION
    assert snap["catalog_uci"] == "c2c4 c7c5"
    assert snap["phases"]["opening_end_move"] == 8
    assert snap["phases"]["middlegame_start_move"] == 9
    assert "phase_evals" in snap
    assert snap["phase_evals"]["opening_standing"] in ("equal", "better", "worse", None)
    assert "accuracy_by_phase" in snap
    assert "opening" in snap["accuracy_by_phase"]


def test_extract_index_fields() -> None:
    game = ImportedGame(
        client_id="c1",
        source="lichess",
        source_game_id="y",
        raw_pgn="",
        time_class="blitz",
    )
    snap = {
        "snapshot_version": 2,
        "user_color": "white",
        "eco": "B20",
        "catalog_uci": "e2e4 c7c5",
        "opening_hierarchy": ["Sicilian Defense", "Open Sicilian"],
        "classified_opening": "Sicilian Defense: Open",
        "canonical_opening": {"catalog_uci": "e2e4 c7c5", "eco": "B20"},
        "accuracy": {"white": 88.5, "black": 82.0},
        "phase_evals": {"opening_standing": "better"},
    }
    fields = extract_index_fields(snap, game)
    assert fields["snapshot_version"] == 2
    assert fields["catalog_uci"] == "e2e4 c7c5"
    assert fields["opening_family"] == "Sicilian Defense"
    assert fields["opening_standing"] == "better"
    assert fields["user_accuracy"] == 88.5
    assert fields["time_class"] == "blitz"
    assert fields["source"] == "lichess"


def test_extract_opening_family_from_classified_name() -> None:
    snap = {"classified_opening": "English Opening: Symmetrical"}
    assert extract_opening_family(snap) == "English Opening"
