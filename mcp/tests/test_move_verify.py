"""Unit tests for move verification helpers."""

from __future__ import annotations

import chess

from chessapp_mcp.move_verify import (
    check_legal,
    fen_key,
    move_in_theory_texts,
    normalize_san,
)


def test_check_legal_e4() -> None:
    fen = chess.STARTING_FEN
    ok, played, err = check_legal(fen, "e4")
    assert ok and played == "e4" and err is None


def test_check_legal_rejects_illegal() -> None:
    fen = chess.STARTING_FEN
    ok, _, err = check_legal(fen, "Nf3")
    assert not ok and err


def test_move_in_theory_at_position() -> None:
    line = "1. d4 d5 2. c4 c6 3. Nc3 Nf6 4. Nf3 e6 5. Bg5 dxc4 6. e4 b5"
    fen = "rnbqkb1r/ppp1pppp/4n3/1p2pP2/2bPP3/2N5/PP3PPP/R1BQKBNR w KQkq - 0 7"
    assert move_in_theory_texts(fen, "b5", [line]) or move_in_theory_texts(
        fen, "b5", ["6. e4 b5 7. e5 h6"]
    )


def test_fen_key_stable() -> None:
    f = chess.Board().fen()
    assert fen_key(f) == " ".join(f.split()[:4])
