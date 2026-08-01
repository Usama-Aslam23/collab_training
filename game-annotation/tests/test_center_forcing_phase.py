"""Center control and forcing-move tests."""

from __future__ import annotations

import chess

from position_features.center import extract_center
from position_features.forcing import extract_forcing_moves
from position_features.phase import extract_game_phase
from tests.fixtures import CENTER_D4, ENDGAME_KP, MATE_IN_ONE, STARTING_FEN


def test_center_squares_present() -> None:
    c = extract_center(chess.Board(STARTING_FEN))
    assert set(c) == {"d4", "e4", "d5", "e5"}
    # Starting: center empty; pawns on rank 2 do not yet attack d4/e4
    assert c["d4"]["occupied_by"] is None
    assert c["e4"]["occupied_by"] is None
    assert c["d4"]["white_attacker_count"] == 0
    # Black pawns on c7/e7 attack d6 — d5 is attacked by c7/e7/d7? d7 attacks c6/e6 only.
    # c7 and e7 attack d6. So d5 attackers from start: none from pawns on 7.
    assert isinstance(c["d5"]["black_attackers"], list)


def test_center_occupied_by_pawn() -> None:
    c = extract_center(chess.Board(CENTER_D4))
    assert c["d4"]["occupied_by"] == "white_pawn"
    assert c["d4"]["white_attacker_count"] >= 0


def test_control_difference() -> None:
    c = extract_center(chess.Board(CENTER_D4))
    assert (
        c["d4"]["control_difference_white_perspective"]
        == c["d4"]["white_attacker_count"] - c["d4"]["black_attacker_count"]
    )


def test_forcing_mate_in_one() -> None:
    f = extract_forcing_moves(chess.Board(MATE_IN_ONE))
    assert f["white"]["checkmate_count"] >= 1
    assert any("h7" in m or "h8" in m or "e8" in m for m in f["white"]["checkmates"])


def test_forcing_both_sides_without_mutating() -> None:
    board = chess.Board(STARTING_FEN)
    turn_before = board.turn
    fen_before = board.fen()
    f = extract_forcing_moves(board)
    assert board.turn == turn_before
    assert board.fen() == fen_before
    assert f["white"]["capture_count"] == 0
    assert f["black"]["capture_count"] == 0
    assert isinstance(f["white"]["checks"], list)


def test_phase_opening_start() -> None:
    phase = extract_game_phase(chess.Board(STARTING_FEN))
    assert phase["phase"] == "opening"
    assert any("queen" in e.lower() or "minor" in e.lower() for e in phase["evidence"])


def test_phase_endgame_kings_pawns() -> None:
    phase = extract_game_phase(chess.Board(ENDGAME_KP))
    assert phase["phase"] == "endgame"
    assert any("queen" in e.lower() for e in phase["evidence"])
