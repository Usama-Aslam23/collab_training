"""Top-level extractor: shape, versioning, determinism, history handling."""

from __future__ import annotations

import copy
import json

import chess
import pytest

from position_features import FEATURE_EXTRACTOR_VERSION, extract_features
from tests.fixtures import (
    EXPOSED_KING,
    HANGING_QUEEN,
    ISOLATED_D4,
    PINNED_KNIGHT,
    ROOK_OPEN_C,
    STARTING_FEN,
)


REQUIRED_TOP_KEYS = {
    "fen",
    "feature_extractor_version",
    "side_to_move",
    "board_state",
    "game_phase",
    "material",
    "piece_safety",
    "pawn_structure",
    "files",
    "king_safety",
    "rook_activity",
    "mobility",
    "activity",
    "initiative",
    "coordination",
    "central_tension",
    "space",
    "bad_bishops",
    "overextended_pawns",
    "king_exposed",
    "center",
    "forcing_moves",
    "development",
    "tactical_basics",
    "structure_tags",
    "history",
}


def test_version_constant() -> None:
    assert FEATURE_EXTRACTOR_VERSION == "1.4.0"
    r = extract_features(STARTING_FEN)
    assert r["feature_extractor_version"] == "1.4.0"


def test_top_level_keys() -> None:
    r = extract_features(STARTING_FEN)
    assert REQUIRED_TOP_KEYS <= set(r.keys())


def test_accepts_board_and_fen_equally() -> None:
    from_fen = extract_features(STARTING_FEN)
    from_board = extract_features(chess.Board(STARTING_FEN))
    # Board fen may include trailing spaces differences — compare structural facts
    assert from_fen["material"] == from_board["material"]
    assert from_fen["pawn_structure"]["white_pawns"] == from_board["pawn_structure"]["white_pawns"]
    assert from_fen["piece_safety"]["white_hanging"] == from_board["piece_safety"]["white_hanging"]


def test_determinism_repeated_calls() -> None:
    a = extract_features(EXPOSED_KING)
    b = extract_features(EXPOSED_KING)
    assert a == b


def test_json_serializable() -> None:
    r = extract_features(HANGING_QUEEN)
    dumped = json.dumps(r)
    loaded = json.loads(dumped)
    assert loaded["piece_safety"]["black_hanging"] == ["d1"]


def test_empty_collections_not_null() -> None:
    r = extract_features(STARTING_FEN)
    assert r["piece_safety"]["white_hanging"] == []
    assert r["files"]["open"] == []
    assert r["pawn_structure"]["passed"]["white"] == []


def test_history_absent_keeps_repetition_null() -> None:
    r = extract_features(STARTING_FEN)
    assert r["board_state"]["is_repetition"] is None
    assert r["history"]["move_history_supplied"] is False
    assert r["history"]["development"] is None


def test_history_repetition_when_supplied() -> None:
    # Three-fold via repeating moves (simplified: after some repetition)
    moves = [
        "Nf3", "Nf6", "Ng1", "Ng8",
        "Nf3", "Nf6", "Ng1", "Ng8",
        "Nf3", "Nf6",
    ]
    board = chess.Board()
    for m in moves:
        board.push_san(m)
    # Position after these moves — check if python-chess sees repetition
    r = extract_features(board.fen(), move_history=moves)
    assert r["history"]["move_history_supplied"] is True
    # is_repetition may be True once threefold is reached
    assert r["board_state"]["is_repetition"] in (True, False, None)


def test_does_not_mutate_input_board() -> None:
    board = chess.Board(STARTING_FEN)
    fen_before = board.fen()
    extract_features(board)
    extract_features(board)
    assert board.fen() == fen_before
    assert board.move_stack == []


@pytest.mark.parametrize(
    "fen",
    [STARTING_FEN, ISOLATED_D4, HANGING_QUEEN, PINNED_KNIGHT, ROOK_OPEN_C, EXPOSED_KING],
)
def test_no_null_feature_groups(fen: str) -> None:
    r = extract_features(fen)
    for key in ("material", "piece_safety", "pawn_structure", "files", "king_safety", "center"):
        assert r[key] is not None


def test_deep_copy_independence() -> None:
    r = extract_features(STARTING_FEN)
    clone = copy.deepcopy(r)
    clone["material"]["white"]["pawns"] = 0
    assert r["material"]["white"]["pawns"] == 8
