"""Tests for grounded position parsing."""

from __future__ import annotations

import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from search.position import coaching_hint_for_position, position_from_moves_text  # noqa: E402
from search.retriever import search  # noqa: E402


def test_alapin_after_4_d4_black_to_move() -> None:
    line = "1. e4 c5 2. c3 d5 3. exd5 Qxd5 4. d4"
    pos = position_from_moves_text(line)
    assert pos["ok"]
    assert pos["side_to_move"] == "black"
    assert "2pq4" in pos["fen"] or "q" in pos["fen"].split("/")[3]
    assert "cxd4" in pos["legal_moves_san"] or "Qe4+" in pos["legal_moves_san"]


def test_coaching_hint_after_last_move() -> None:
    line = "1. e4 c5 2. c3 d5 3. exd5 Qxd5 4. d4"
    pos = position_from_moves_text(line)
    hint = coaching_hint_for_position(pos, user_query="what to play after 4. d4")
    assert hint
    assert "black" in hint.lower()
    assert "d4" in hint
    assert "not 'd4'" in hint or "not \"d4\"" in hint or "not 'd4' again" in hint.lower()


def test_search_includes_position() -> None:
    r = search("1. e4 c5 2. c3 d5 3. exd5 Qxd5 4. d4", top_k=2)
    assert r.position
    assert r.position["fen"]
    assert r.position["side_to_move"] == "black"
