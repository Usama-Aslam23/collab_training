"""Structure tags with phase gating (§23)."""

from __future__ import annotations

import chess

from position_features.extractor import extract_features
from position_features.pawn_structure import extract_pawn_structure
from position_features.structure_tags import extract_structure_tags
from tests.fixtures import DOUBLED_C, ENDGAME_KP, ISOLATED_D4, LOCKED_CENTER, PASSED_A5


def test_iqp_middlegame_tag() -> None:
    # Isolated d4 with phase forced to middlegame → iqp_structure (not endgame tag)
    board = chess.Board(ISOLATED_D4)
    pawn = extract_pawn_structure(board)
    tags = extract_structure_tags(
        board, {k: v for k, v in pawn.items() if k != "files"}, phase="middlegame"
    )
    names = [t["tag"] for t in tags["tags"]]
    assert "iqp_structure" in names
    assert "isolated_pawn_endgame_weakness" not in names


def test_iqp_endgame_tag() -> None:
    board = chess.Board(ISOLATED_D4)
    pawn = extract_pawn_structure(board)
    tags = extract_structure_tags(board, {k: v for k, v in pawn.items() if k != "files"}, phase="endgame")
    names = [t["tag"] for t in tags["tags"]]
    assert "isolated_pawn_endgame_weakness" in names
    assert "iqp_structure" not in names


def test_doubled_and_passed_gated() -> None:
    board = chess.Board(DOUBLED_C)
    r = extract_features(board.fen())
    assert r["structure_tags"]["phase"] == "endgame"
    tag_names = [t["tag"] for t in r["structure_tags"]["tags"]]
    assert "doubled_pawns_endgame_weakness" in tag_names


def test_passed_endgame() -> None:
    r = extract_features(PASSED_A5)
    names = [t["tag"] for t in r["structure_tags"]["tags"]]
    assert "passed_pawn_endgame" in names


def test_closed_center_not_in_endgame() -> None:
    board = chess.Board(LOCKED_CENTER)
    pawn = extract_pawn_structure(board)
    tags_eg = extract_structure_tags(
        board, {k: v for k, v in pawn.items() if k != "files"}, phase="endgame"
    )
    assert not any(t["tag"] == "closed_center" for t in tags_eg["tags"])
    tags_mg = extract_structure_tags(
        board, {k: v for k, v in pawn.items() if k != "files"}, phase="middlegame"
    )
    assert any(t["tag"] == "closed_center" for t in tags_mg["tags"])


def test_endgame_kp_no_crash() -> None:
    r = extract_features(ENDGAME_KP)
    assert "tags" in r["structure_tags"]
