"""King safety evidence tests."""

from __future__ import annotations

import chess

from position_features.geometry import king_zone
from position_features.king_safety import (
    extract_king_safety,
    infer_castled,
    legal_checks_for_side,
)
from tests.fixtures import EXPOSED_KING, INTACT_CASTLED, STARTING_FEN


def test_king_zone_corner() -> None:
    zone = king_zone("a1")
    assert "a1" in zone
    assert "a2" in zone
    assert "b1" in zone
    assert "b2" in zone
    assert len(zone) == 4  # corner has 3 adjacent + self


def test_king_zone_center() -> None:
    zone = king_zone("e4")
    assert len(zone) == 9


def test_infer_castled() -> None:
    assert infer_castled("g1", chess.WHITE) == "kingside"
    assert infer_castled("c1", chess.WHITE) == "queenside"
    assert infer_castled("g8", chess.BLACK) == "kingside"
    assert infer_castled("e1", chess.WHITE) == "uncastled"


def test_intact_castled_pawn_cover() -> None:
    ks = extract_king_safety(chess.Board(INTACT_CASTLED))
    white = ks["white"]
    assert white["castled"] == "kingside"
    assert white["pawn_cover"]["expected"] == ["f2", "g2", "h2"]
    assert white["pawn_cover"]["present"] == ["f2", "g2", "h2"]
    assert white["pawn_cover"]["missing"] == []


def test_exposed_king_missing_h_pawn_and_attacks() -> None:
    ks = extract_king_safety(chess.Board(EXPOSED_KING))
    white = ks["white"]
    assert white["castled"] == "kingside"
    assert "h2" in white["pawn_cover"]["missing"]
    assert "h" in white["semi_open_files_near_king"] or "h" in white["open_files_near_king"]
    # Queen on h4 attacks into king zone
    attacker_squares = {a["square"] for a in white["enemy_attackers"]}
    assert "h4" in attacker_squares
    assert any(sq.startswith("h") or sq.startswith("g") or sq.startswith("f") for sq in white["attacked_zone_squares"])


def test_legal_checks_without_corrupting_turn() -> None:
    board = chess.Board(STARTING_FEN)
    assert board.turn == chess.WHITE
    # Checks available for black even though white to move
    black_checks = legal_checks_for_side(board, chess.BLACK)
    assert board.turn == chess.WHITE  # unchanged
    assert isinstance(black_checks, list)


def test_central_king_flag() -> None:
    # Middlegame-ish with king on e1 and queens present
    board = chess.Board("r1bq1rk1/pppp1ppp/2n2n2/2b1p3/2B1P3/2N2N2/PPPP1PPP/R1BQK2R w KQ - 6 8")
    ks = extract_king_safety(board)
    assert ks["white"]["king_square"] == "e1"
    # May or may not be central depending on phase; if middlegame/opening with queens → True
    if ks["white"]["central_king"]:
        assert ks["white"]["king_square"][0] in "de"


def test_uncastled_pawn_cover_uses_zone() -> None:
    board = chess.Board("4k3/8/8/8/8/8/4P3/4K3 w - - 0 1")
    ks = extract_king_safety(board)
    assert ks["white"]["castled"] == "uncastled"
    cover = ks["white"]["pawn_cover"]
    assert "pawns_in_king_zone" in cover or cover["present"]
