"""Tests for coach position extraction."""

from __future__ import annotations

from chessapp.agent.position_grounding import (
    authoritative_position,
    extract_fen_from_coach_text,
    moves_san_to_moves_text,
)


def test_extract_fen_from_coach_block() -> None:
    text = (
        "---\n**Coach board (setup) (authoritative — answer about this position)**\n"
        "- FEN: `rnbqkb1r/pp3ppp/2p2n2/3p4/3P4/4PN2/PP3PPP/RNBQKB1R w KQkq - 0 6`\n"
    )
    fen = extract_fen_from_coach_text(text)
    assert fen and "3P4" in fen


def test_authoritative_from_board_context() -> None:
    messages = [
        {
            "role": "user",
            "content": "What should the plan be here?",
            "board_context": {
                "fen": "rnbqkb1r/pp3ppp/2p2n2/3p4/3P4/4PN2/PP3PPP/RNBQKB1R w KQkq - 0 6",
                "moves_san": ["d4", "d5", "Nf3", "Nf6", "e3", "c6"],
            },
        }
    ]
    fen, moves_san, moves_text = authoritative_position(messages)
    assert fen
    assert moves_san
    assert moves_text and "1." in moves_text


def test_moves_san_to_text() -> None:
    assert moves_san_to_moves_text(["e4", "e5"]) == "1. e4 e5"
