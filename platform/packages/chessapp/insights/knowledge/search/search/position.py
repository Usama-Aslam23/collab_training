"""Parse move text into a grounded FEN and legal continuations (any opening)."""

from __future__ import annotations

import re
from typing import Any

import chess

from chessapp.insights.knowledge.parser.moves import extract_san_tokens

from .retriever import MOVE_IN_QUERY_RE, query_to_uci

MAX_LEGAL_MOVES = 18


def coaching_hint_for_position(pos: dict[str, Any], *, user_query: str | None = None) -> str | None:
    """Short agent-facing note: whose turn it is and what not to verify."""
    if not pos.get("ok"):
        return None
    stm = pos.get("side_to_move") or "?"
    applied = pos.get("moves_applied_san") or []
    legal = pos.get("legal_moves_san") or []
    parts = [f"It is {stm}'s turn to move."]
    if applied and user_query and re.search(r"\bafter\b", user_query, re.I):
        parts.append(
            f"The line already includes {applied[-1]!r}. "
            f"Recommend and verify only {stm} moves (see legal_moves_san), "
            f"not {applied[-1]!r} again."
        )
    if legal:
        preview = ", ".join(legal[:8])
        if len(legal) > 8:
            preview += ", …"
        parts.append(f"Legal {stm} moves include: {preview}.")
    return " ".join(parts)


def _fen_key(fen: str) -> str:
    parts = fen.split()
    if len(parts) < 4:
        return fen
    return " ".join(parts[:4])


def _replay_tokens(
    tokens: list[str],
    *,
    starting_fen: str | None = None,
) -> tuple[chess.Board, list[str], bool]:
    board = chess.Board(starting_fen) if starting_fen else chess.Board()
    applied: list[str] = []
    for token in tokens:
        try:
            board.push_san(token)
            applied.append(token)
        except (chess.InvalidMoveError, chess.IllegalMoveError, ValueError):
            return board, applied, False
    return board, applied, True


def position_from_moves_text(
    moves_text: str,
    *,
    starting_fen: str | None = None,
) -> dict[str, Any]:
    """
    Replay SAN from ``moves_text`` and return authoritative position fields.

    Uses the same move normalization as opening-theory retrieval.
    """
    text = moves_text.strip()
    if not text:
        return {"ok": False, "error": "empty_moves_text"}

    if not MOVE_IN_QUERY_RE.search(text):
        return {"ok": False, "error": "no_numbered_moves_in_text"}

    if starting_fen:
        try:
            chess.Board(starting_fen)
        except ValueError as e:
            return {"ok": False, "error": f"invalid_starting_fen: {e}"}

    query_uci, fen_key_val, _ = query_to_uci(text)
    tokens = extract_san_tokens(text)
    if not tokens:
        return {"ok": False, "error": "no_san_tokens"}

    board, moves_applied, replay_ok = _replay_tokens(tokens, starting_fen=starting_fen)
    fen = board.fen()
    uci = " ".join(m.uci() for m in board.move_stack)

    legal_moves = list(board.legal_moves)
    legal_moves.sort(
        key=lambda m: (
            0 if board.is_capture(m) else 1,
            0 if board.gives_check(m) else 1,
        )
    )
    legal: list[str] = []
    for move in legal_moves[:MAX_LEGAL_MOVES]:
        try:
            legal.append(board.san(move))
        except ValueError:
            legal.append(move.uci())

    out: dict[str, Any] = {
        "ok": True,
        "fen": fen,
        "fen_key": fen_key_val or _fen_key(fen),
        "side_to_move": "white" if board.turn == chess.WHITE else "black",
        "query_uci": query_uci or uci,
        "moves_applied_san": moves_applied,
        "move_count": len(moves_applied),
        "parse_ok": replay_ok and len(moves_applied) == len(tokens),
        "legal_moves_san": legal,
    }
    hint = coaching_hint_for_position(out, user_query=text)
    if hint:
        out["coaching_hint"] = hint
    return out


def extract_moves_query_from_user_text(user_text: str) -> str | None:
    """Pull the longest move-sequence-like span from a free-form question."""
    if not user_text or not MOVE_IN_QUERY_RE.search(user_text):
        return None
    start = re.search(r"1\.\s*\S", user_text, re.I)
    if not start:
        return None
    from_start = user_text[start.start() :].strip()
    best: str | None = None
    for m in re.finditer(
        r"(1\.\s*\S+(?:\s+(?:\d+\.(?:\.\.)?\s*\S+))+)",
        from_start,
        re.I,
    ):
        span = m.group(1).strip()
        if best is None or len(span) > len(best):
            best = span
    return best or from_start
