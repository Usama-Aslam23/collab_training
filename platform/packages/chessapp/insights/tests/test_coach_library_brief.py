"""Coach library brief — compact LLM payload."""

from __future__ import annotations

from chessapp.insights.coach_library_brief import (
    build_coach_library_brief,
    build_coach_player_report,
)


def test_coach_player_report_omits_mistake_totals() -> None:
    brief = build_coach_player_report(
        {
            "scope_label": "Rapid · last 50",
            "games_with_snapshot": 50,
            "mistake_totals": {"blunder": 99, "mistake": 200, "inaccuracy": 300},
            "phase_mistakes": {"middlegame": {"blunder": 50}},
            "top_motifs": [{"motif": "fork", "count": 12}],
            "top_openings": [
                {"name": "Sicilian Defense: Dragon Variation", "eco": "B76", "count": 10, "results": {"win": 5, "draw": 1, "loss": 4}}
            ],
            "structures_habits": [
                {
                    "name": "Dragon Formation",
                    "games": 8,
                    "record": {"win": 4, "draw": 0, "loss": 4},
                    "score_pct": 50.0,
                    "avg_accuracy": 82.0,
                }
            ],
            "study_queue": [{"label": "blunder move 12", "game_id": 1}],
        }
    )
    assert "mistake_totals" not in brief
    assert "phase_mistakes" not in brief
    assert brief["missed_motifs"][0]["motif"] == "fork"
    assert "Dragon" in brief["openings"][0]["name"]
    assert brief["structures"][0]["name"] == "Dragon Formation"


def test_coach_library_brief_color_split() -> None:
    brief = build_coach_library_brief(
        {
            "spec_applied": {"scope_label": "Rapid · last 100"},
            "slices": {
                "all": {"games_matched": 100, "overall": {"games": 100, "record": {"win": 44, "draw": 0, "loss": 56}, "score_pct": 44.0, "mistake_totals": {"blunder": 1}}},
            },
            "repertoire_by_color": {
                "white": {
                    "games_matched": 40,
                    "overall": {"games": 40, "record": {"win": 20, "draw": 0, "loss": 20}, "score_pct": 50.0},
                    "opening_tree": [{"opening": "Queen's Gambit", "games": 10, "variations": [{"variation": "Queen's Gambit Declined", "games": 8, "score_pct": 55.0}]}],
                    "by_variation": [{"variation": "Queen's Gambit Declined", "games": 8, "score_pct": 55.0}],
                    "by_structure": [{"name": "Carlsbad", "games": 5, "score_pct": 60.0}],
                    "missed_motifs": [{"motif": "pin", "count": 3}],
                    "motifs_by_structure": [],
                    "variation_weaknesses": [],
                },
                "black": {
                    "games_matched": 60,
                    "overall": {"games": 60, "record": {"win": 24, "draw": 0, "loss": 36}, "score_pct": 40.0},
                    "opening_tree": [{"opening": "Sicilian", "games": 20, "variations": [{"variation": "Sicilian Defense: Dragon Variation", "games": 12, "score_pct": 58.0}]}],
                    "by_variation": [{"variation": "Sicilian Defense: Dragon Variation", "games": 12, "score_pct": 58.0}],
                    "by_structure": [{"name": "Dragon Formation", "games": 10, "score_pct": 52.0}],
                    "missed_motifs": [{"motif": "fork", "count": 8}],
                    "motifs_by_structure": [],
                    "variation_weaknesses": [{"label": "Old Indian", "games": 5, "score_pct": 20.0}],
                },
            },
            "player_report": {
                "study_queue": [{"label": "review", "game_id": 2}],
            },
        }
    )
    assert brief["scope_label"] == "Rapid · last 100"
    assert "as_white" in brief
    assert "as_black" in brief
    assert "mistake_totals" not in str(brief)
    assert "Dragon Variation" in str(brief["as_black"])
    assert brief["study_queue"]
