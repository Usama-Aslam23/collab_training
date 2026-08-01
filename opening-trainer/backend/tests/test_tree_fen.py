"""Tests for FEN enrichment on prep/course trees."""

from __future__ import annotations

import chess

from app.line_steps import steps_with_fen
from app.prep_tree import enrich_tree_with_fens, empty_root


def test_enrich_tree_with_fens_main_line() -> None:
    root = empty_root()
    root["children"] = [
        {"san": "e4", "comment": "", "arrows": [], "children": [
            {"san": "e5", "comment": "", "arrows": [], "children": []},
        ]},
    ]
    enriched = enrich_tree_with_fens(root, None)
    assert enriched["fen"] == chess.Board().fen()
    assert enriched["children"][0]["fen"]
    assert enriched["children"][0]["children"][0]["fen"]


def test_steps_with_fen() -> None:
    steps = steps_with_fen(
        [{"moves": ["e4"], "comment": "", "arrows": []}, {"moves": ["e5"], "comment": "", "arrows": []}],
        None,
    )
    assert len(steps) == 2
    assert steps[0]["fen"] == chess.Board().fen()
    assert steps[1]["fen"]
