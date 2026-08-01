"""
Golden-position regression suite.

Each case encodes manually reviewed expectations for First Production Scope.
If extraction rules change intentionally, update fixtures AND bump version.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import pytest

from position_features import extract_features
from tests.fixtures import (
    CONNECTED_ROOKS,
    EXPOSED_KING,
    HANGING_QUEEN,
    INTACT_CASTLED,
    ISOLATED_D4,
    LOCKED_CENTER,
    MATE_IN_ONE,
    OPPOSITE_BISHOPS,
    PASSED_A5,
    PINNED_KNIGHT,
    ROOK_OPEN_C,
    STARTING_FEN,
    TWO_ISLANDS,
)


@dataclass(frozen=True)
class GoldenCase:
    name: str
    fen: str
    checks: dict[str, Any] = field(default_factory=dict)


GOLDEN_CASES: list[GoldenCase] = [
    GoldenCase(
        "starting_opening",
        STARTING_FEN,
        {
            "phase": "opening",
            "material_diff": 0,
            "white_hanging": [],
            "open_files": [],
            "white_isolated": [],
        },
    ),
    GoldenCase(
        "isolated_and_passed_d4",
        ISOLATED_D4,
        {
            "white_isolated": ["d4"],
            "white_passed_squares": ["d4"],
        },
    ),
    GoldenCase(
        "hanging_black_queen",
        HANGING_QUEEN,
        {
            "black_hanging": ["d1"],
            "black_undefended_contains": "d1",
        },
    ),
    GoldenCase(
        "absolute_pin",
        PINNED_KNIGHT,
        {
            "black_pinned": ["e7"],
        },
    ),
    GoldenCase(
        "intact_castled_shield",
        INTACT_CASTLED,
        {
            "white_castled": "kingside",
            "white_cover_missing": [],
            "white_cover_present": ["f2", "g2", "h2"],
        },
    ),
    GoldenCase(
        "exposed_castled_king",
        EXPOSED_KING,
        {
            "white_castled": "kingside",
            "white_cover_missing_contains": "h2",
            "enemy_attacker_on": "h4",
        },
    ),
    GoldenCase(
        "rook_open_c",
        ROOK_OPEN_C,
        {
            "white_rook_open_contains": "c1",
        },
    ),
    GoldenCase(
        "connected_rooks",
        CONNECTED_ROOKS,
        {
            "white_connected_rooks": True,
        },
    ),
    GoldenCase(
        "locked_center",
        LOCKED_CENTER,
        {
            "center_locked": True,
        },
    ),
    GoldenCase(
        "passed_a_pawn",
        PASSED_A5,
        {
            "white_passed_squares": ["a5"],
            "distance_a5": 3,
        },
    ),
    GoldenCase(
        "two_pawn_islands",
        TWO_ISLANDS,
        {
            "white_island_count": 2,
        },
    ),
    GoldenCase(
        "opposite_bishops",
        OPPOSITE_BISHOPS,
        {
            "imbalance_type": "opposite_colored_bishops",
        },
    ),
    GoldenCase(
        "mate_in_one_forcing",
        MATE_IN_ONE,
        {
            "white_has_checkmate": True,
        },
    ),
]


def _apply_checks(result: dict[str, Any], checks: dict[str, Any]) -> None:
    if "phase" in checks:
        assert result["game_phase"]["phase"] == checks["phase"]
    if "material_diff" in checks:
        assert result["material"]["difference_cp_white_perspective"] == checks["material_diff"]
    if "white_hanging" in checks:
        assert result["piece_safety"]["white_hanging"] == checks["white_hanging"]
    if "black_hanging" in checks:
        assert result["piece_safety"]["black_hanging"] == checks["black_hanging"]
    if "black_undefended_contains" in checks:
        assert checks["black_undefended_contains"] in result["piece_safety"]["black_undefended"]
    if "black_pinned" in checks:
        assert result["piece_safety"]["black_pinned"] == checks["black_pinned"]
    if "open_files" in checks:
        assert result["files"]["open"] == checks["open_files"]
    if "white_isolated" in checks:
        assert result["pawn_structure"]["isolated"]["white"] == checks["white_isolated"]
    if "white_passed_squares" in checks:
        got = [p["square"] for p in result["pawn_structure"]["passed"]["white"]]
        assert got == checks["white_passed_squares"]
    if "distance_a5" in checks:
        p = next(x for x in result["pawn_structure"]["passed"]["white"] if x["square"] == "a5")
        assert p["distance_to_promotion"] == checks["distance_a5"]
    if "white_castled" in checks:
        assert result["king_safety"]["white"]["castled"] == checks["white_castled"]
    if "white_cover_missing" in checks:
        assert result["king_safety"]["white"]["pawn_cover"]["missing"] == checks["white_cover_missing"]
    if "white_cover_present" in checks:
        assert result["king_safety"]["white"]["pawn_cover"]["present"] == checks["white_cover_present"]
    if "white_cover_missing_contains" in checks:
        assert checks["white_cover_missing_contains"] in result["king_safety"]["white"]["pawn_cover"]["missing"]
    if "enemy_attacker_on" in checks:
        squares = {a["square"] for a in result["king_safety"]["white"]["enemy_attackers"]}
        assert checks["enemy_attacker_on"] in squares
    if "white_rook_open_contains" in checks:
        squares = [x["square"] for x in result["rook_activity"]["white_rooks_on_open_files"]]
        assert checks["white_rook_open_contains"] in squares
    if "white_connected_rooks" in checks:
        assert bool(result["rook_activity"]["white_connected_rooks"]) is checks["white_connected_rooks"]
    if "center_locked" in checks:
        assert result["pawn_structure"]["center"]["locked"] is checks["center_locked"]
    if "white_island_count" in checks:
        assert result["pawn_structure"]["pawn_islands"]["white"]["count"] == checks["white_island_count"]
    if "imbalance_type" in checks:
        types = [i["type"] for i in result["material"]["imbalances"]]
        assert checks["imbalance_type"] in types
    if "white_has_checkmate" in checks:
        assert (result["forcing_moves"]["white"]["checkmate_count"] > 0) is checks["white_has_checkmate"]


@pytest.mark.parametrize("case", GOLDEN_CASES, ids=lambda c: c.name)
def test_golden_position(case: GoldenCase) -> None:
    result = extract_features(case.fen)
    assert result["feature_extractor_version"] == "1.4.0"
    _apply_checks(result, case.checks)


def test_golden_suite_not_empty() -> None:
    assert len(GOLDEN_CASES) >= 10
