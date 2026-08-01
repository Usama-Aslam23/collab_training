"""Tests for structure theory loading."""

from __future__ import annotations

import chess

from chessapp.analysis.enrichment.chess_structure.coach_payload import build_pawn_structure_payload
from chessapp.analysis.enrichment.chess_structure.theory import load_structure_prose, spec_for_id


def test_spec_for_isolani_has_source() -> None:
    spec = spec_for_id("isolani")
    assert spec is not None
    assert spec.source_file == "queens_gambit_family_isolani.txt"


def test_load_structure_prose_nonempty() -> None:
    spec = spec_for_id("carlsbad")
    assert spec and spec.source_file
    prose = load_structure_prose(spec.source_file, max_chars=500)
    assert prose
    assert len(prose) <= 520


def test_build_payload_open_sicilian_may_be_empty() -> None:
    fen = "rnb1kbnr/pp2pppp/8/2pq4/3P4/2P5/PP3PPP/RNBQKBNR b KQkq - 0 4"
    chess.Board(fen)
    payload = build_pawn_structure_payload(fen, top_n=2, min_confidence=0.5)
    assert payload["fen"] == fen
    assert isinstance(payload.get("structures"), list)


def test_build_payload_carlsbad() -> None:
    fen = "rnbqkb1r/pp3ppp/2p2n2/3p4/3P4/4PN2/PP3PPP/RNBQKB1R w KQkq - 0 6"
    payload = build_pawn_structure_payload(fen, top_n=2, min_confidence=0.5)
    assert payload.get("structures")
    assert payload["primary_structure"]["id"] == "carlsbad"
    assert payload["structures"][0].get("theory_excerpt")
