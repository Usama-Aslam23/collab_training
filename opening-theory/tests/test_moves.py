from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from parser.moves import (  # noqa: E402
    apply_moves_to_board,
    sanitize_move_line,
    slug_to_moves_san,
)


def test_slug_black_move_not_white():
    assert slug_to_moves_san("1.e4_1...c5_2.Nf3") == "1. e4 1... c5 2. Nf3"


def test_slug_dragon_line_parses():
    slug = (
        "1.e4_1...c5_2.Nf3_2...d6_3.d4_3...cxd4_4.Nxd4_4...Nf6_5.Nc3_5...g6_6.Bc4_6...Bg7"
    )
    san = slug_to_moves_san(slug)
    _, _, count, ok = apply_moves_to_board(san)
    assert ok is True
    assert count == 12


def test_sanitize_strips_prose_tail():
    line = "6. Bc4 is an older sideline, very similar to the Fischer-Sozin"
    assert sanitize_move_line(line) is None


def test_sanitize_keeps_real_move_line():
    line = "1. e4 c5 2. Nf3 d6 3. d4 cxd4"
    assert sanitize_move_line(line) == "1. e4 c5 2. Nf3 d6 3. d4 cxd4"
