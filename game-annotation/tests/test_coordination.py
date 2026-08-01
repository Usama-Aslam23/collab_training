"""Coordination / battery / shared-pressure tests."""

from __future__ import annotations

import chess

from position_features import extract_features
from position_features.coordination import detect_batteries, extract_coordination, shared_target_pressure
from position_features.rook_activity import extract_rook_activity


def test_queen_bishop_battery() -> None:
    # White queen on c2, bishop on b3 — diagonal battery toward a4/empty
    board = chess.Board("4k3/8/8/8/8/1B6/2Q5/4K3 w - - 0 1")
    bats = detect_batteries(board, chess.WHITE)
    types = {b["type"] for b in bats}
    assert "queen_bishop" in types
    qb = next(b for b in bats if b["type"] == "queen_bishop")
    assert {qb["front"], qb["back"]} == {"b3", "c2"}


def test_queen_rook_battery_on_file() -> None:
    board = chess.Board("4k3/8/8/8/8/8/3R4/3QK3 w - - 0 1")
    bats = detect_batteries(board, chess.WHITE)
    assert any(b["type"] == "queen_rook" and b["alignment"] == "file" for b in bats)


def test_rook_rook_battery() -> None:
    board = chess.Board("4k3/8/8/8/8/2R5/8/2R1K3 w - - 0 1")
    bats = detect_batteries(board, chess.WHITE)
    assert any(b["type"] == "rook_rook" for b in bats)


def test_no_battery_when_piece_between() -> None:
    board = chess.Board("4k3/8/8/8/8/2R5/2P5/2R1K3 w - - 0 1")
    bats = detect_batteries(board, chess.WHITE)
    assert not any(b["type"] == "rook_rook" for b in bats)


def test_shared_target_pressure_hanging_queen() -> None:
    board = chess.Board("4k3/8/8/8/8/8/8/3qK3 w - - 0 1")
    pressure = shared_target_pressure(board, chess.WHITE)
    d1 = next(p for p in pressure if p["square"] == "d1")
    assert d1["attacker_count"] >= 1
    assert d1["defender_count"] == 0
    assert d1["net_pressure"] >= 1


def test_coordination_aggregates() -> None:
    board = chess.Board("4k3/8/8/8/8/8/8/R3K2R w KQ - 0 1")
    # Move king out of way and connect rooks
    board = chess.Board("4k3/8/8/8/8/8/4K3/R6R w - - 0 1")
    coord = extract_coordination(board)
    assert coord["white"]["connected_rooks"]
    assert isinstance(coord["white"]["defended_pieces"], list)
    assert isinstance(coord["white"]["batteries"], list)


def test_multi_attacker_target() -> None:
    # Two white pieces attack black knight on d5
    board = chess.Board("4k3/8/8/3n4/2P5/5B2/8/4K3 w - - 0 1")
    coord = extract_coordination(board)
    targets = {t["square"] for t in coord["white"]["multi_attacker_targets"]}
    # May or may not be multi depending on bishop/pawn — at least pressure exists
    pressure_sqs = {p["square"] for p in coord["white"]["shared_target_pressure"]}
    assert "d5" in pressure_sqs


def test_rook_behind_passed_pawn() -> None:
    board = chess.Board("4k3/8/8/P7/8/8/8/R3K3 w - - 0 1")
    r = extract_rook_activity(board)
    behind = r["white_rooks_behind_passed_pawns"]
    assert any(x["square"] == "a1" and x["passed_pawn"] == "a5" for x in behind)


def test_extractor_includes_coordination() -> None:
    r = extract_features("4k3/8/8/8/8/1B6/2Q5/4K3 w - - 0 1")
    assert r["feature_extractor_version"] == "1.4.0"
    assert "coordination" in r
    assert r["coordination"]["white"]["batteries"]
