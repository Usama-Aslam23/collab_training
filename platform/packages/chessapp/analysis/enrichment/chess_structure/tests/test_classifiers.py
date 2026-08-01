"""Classifier unit tests (not tied to positions.txt)."""

from __future__ import annotations

import chess

from chess_structure import analyze_position, classify_structures
from chessapp.analysis.enrichment.chess_structure.tests.conftest import play_moves, structure_ids_for


def test_analyze_position_shape() -> None:
  from chessapp.analysis.enrichment.chess_structure.tests.positions_loader import load_position_cases

  fen = next(c.fen for c in load_position_cases() if c.structure_ids)
  out = analyze_position(fen)
  assert set(out.keys()) == {"features", "structures", "primary_structure"}
  assert out["primary_structure"] == out["structures"][0]["id"]
  assert out["features"]["fen"] == chess.Board(fen).fen()


def test_same_fen_same_structures_regardless_of_move_order() -> None:
  line_a = play_moves("d4 d5 c4 e6 Nc3 Nf6 cxd5 exd5")
  line_b = play_moves("d4 e6 c4 d5 Nc3 Nf6 cxd5 exd5")
  assert line_a.fen() == line_b.fen()
  assert structure_ids_for(line_a.fen()) == structure_ids_for(line_b.fen())


def test_classify_sorted_by_confidence() -> None:
  from chessapp.analysis.enrichment.chess_structure.tests.positions_loader import load_position_cases

  fen = next(c.fen for c in load_position_cases() if "hedgehog" in c.structure_labels)
  hits = classify_structures(chess.Board(fen))
  confidences = [float(h.get("confidence", 0)) for h in hits]
  assert confidences == sorted(confidences, reverse=True)


def test_dragon_requires_bishop_on_g7() -> None:
  fen_no_bishop = "rnbqk2r/pp2pp1p/3p2np/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"
  assert "dragon" not in structure_ids_for(fen_no_bishop)
