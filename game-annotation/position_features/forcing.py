"""Forcing-move facts for both sides (section 19) — legal move enumeration."""

from __future__ import annotations

from typing import Any

import chess

from position_features.geometry import COLOR_NAME


def _forcing_for_side(board: chess.Board, color: bool) -> dict[str, Any]:
    b = board.copy(stack=False)
    if b.turn != color:
        b.turn = color
        b.ep_square = None

    checks: list[str] = []
    captures: list[str] = []
    promotions: list[str] = []
    checkmates: list[str] = []

    for move in b.legal_moves:
        san = b.san(move)
        is_capture = b.is_capture(move)
        is_check = b.gives_check(move)
        is_promo = move.promotion is not None

        if is_check:
            checks.append(san)
        if is_capture:
            captures.append(san)
        if is_promo:
            promotions.append(san)

        if is_check:
            b.push(move)
            if b.is_checkmate():
                checkmates.append(san)
            b.pop()

    for lst in (checks, captures, promotions, checkmates):
        lst.sort()

    return {
        "checks": checks,
        "captures": captures,
        "promotions": promotions,
        "checkmates": checkmates,
        "check_count": len(checks),
        "capture_count": len(captures),
        "promotion_count": len(promotions),
        "checkmate_count": len(checkmates),
    }


def extract_forcing_moves(board: chess.Board) -> dict[str, Any]:
    return {
        COLOR_NAME[chess.WHITE]: _forcing_for_side(board, chess.WHITE),
        COLOR_NAME[chess.BLACK]: _forcing_for_side(board, chess.BLACK),
    }
