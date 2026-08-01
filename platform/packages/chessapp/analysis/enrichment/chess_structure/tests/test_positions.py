"""Tests driven by chess_structure/tests/positions.txt."""

from __future__ import annotations

from typing import Any

import chess
import pytest

from chessapp.analysis.enrichment.chess_structure.catalog import OFFICIAL_STRUCTURE_IDS
from chessapp.analysis.enrichment.chess_structure.classifiers import classify_structures
from chessapp.analysis.enrichment.chess_structure.features import extract_position_features
from chessapp.analysis.enrichment.chess_structure.tests.positions_loader import (
    PositionCase,
    feature_cases,
    load_position_cases,
    structure_cases,
)


def _hit_for_side(hits: list[dict[str, Any]], structure_id: str, side: str) -> dict[str, Any] | None:
    matching = [h for h in hits if h["id"] == structure_id]
    if not matching:
        return None
    if not side:
        return matching[0]
    if side == "W":
        for h in matching:
            if h.get("side") == "white":
                return h
            if h.get("orientation") == "white" or h.get("binder") == "white":
                return h
    if side == "B":
        for h in matching:
            if h.get("side") == "black":
                return h
            if h.get("orientation") == "black" or h.get("binder") == "black":
                return h
    return matching[0]


def _apply_feature_checks(features: dict[str, Any], checks: dict[str, Any]) -> None:
    if "semiopenfiles" in checks:
        spec = checks["semiopenfiles"]
        if "w" in spec:
            assert set(spec["w"]).issubset(set(features["semi_open_white"]))
        if "b" in spec:
            assert set(spec["b"]).issubset(set(features["semi_open_black"]))
    if "openfiles" in checks:
        assert set(checks["openfiles"]).issubset(set(features["open_files"]))
    if "pawn_islands" in checks:
        spec = checks["pawn_islands"]
        if "w" in spec:
            assert len(features["pawn_islands_white"]) == spec["w"]
        if "b" in spec:
            assert len(features["pawn_islands_black"]) == spec["b"]
    if "doubled_pawns" in checks:
        spec = checks["doubled_pawns"]
        for color_key, field in (("w", "doubled_pawns_white"), ("b", "doubled_pawns_black")):
            if color_key not in spec:
                continue
            files = spec[color_key]
            doubled = features[field]
            for file_ in files:
                assert any(p[0] == file_ for p in doubled), (
                    f"expected doubled {color_key} pawns on {file_}"
                )
            if files == []:
                assert doubled == []
    if "passed_pawns" in checks:
        spec = checks["passed_pawns"]
        for color_key, field in (("w", "passed_pawns_white"), ("b", "passed_pawns_black")):
            if color_key not in spec:
                continue
            files = spec[color_key]
            passed = features[field]
            for file_ in files:
                assert any(p[0] == file_ for p in passed), (
                    f"expected passed {color_key} pawn on {file_}"
                )
            if files == []:
                assert passed == []


@pytest.mark.parametrize("case", structure_cases(), ids=lambda c: f"L{c.line_no}_{c.label}")
def test_position_structure(case: PositionCase) -> None:
    board = chess.Board(case.fen)
    features = extract_position_features(board)
    hits = classify_structures(board, features)
    found = {h["id"] for h in hits}

    missing = case.structure_ids - found
    assert not missing, (
        f"line {case.line_no}: expected {case.structure_labels} -> {case.structure_ids}, "
        f"got {found} (hits={hits})"
    )

    for sid in case.structure_ids:
        assert sid in OFFICIAL_STRUCTURE_IDS
        if case.side:
            assert _hit_for_side(hits, sid, case.side) is not None, (
                f"line {case.line_no}: {sid} not found for side {case.side}"
            )

    if "queenside_minority" in case.structure_labels:
        carl = next(h for h in hits if h["id"] == "carlsbad")
        assert "minority_attack" in carl.get("plan_hints", [])


@pytest.mark.parametrize("case", feature_cases(), ids=lambda c: f"L{c.line_no}_{c.label}")
def test_position_features(case: PositionCase) -> None:
    features = extract_position_features(case.fen)
    assert features["fen"] == chess.Board(case.fen).fen()
    for check in case.feature_checks:
        _apply_feature_checks(features, check)


def test_positions_file_loads_at_least_one_case() -> None:
    cases = load_position_cases()
    assert len(cases) >= 16
    assert any(c.expects_structure for c in cases)
    assert any(c.feature_checks for c in cases)
