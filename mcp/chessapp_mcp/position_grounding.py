"""Extract authoritative FEN / move list from coach chat messages."""

from __future__ import annotations

import re
from typing import Any

_FEN_IN_COACH_BLOCK = re.compile(r"-\s*FEN:\s*`([^`]+)`", re.I)
_FEN_LOOSE = re.compile(
    r"\b([rnbqkpRNBQKP1-8]{8}/[rnbqkpRNBQKP1-8]{8}/[rnbqkpRNBQKP1-8]{8}/"
    r"[rnbqkpRNBQKP1-8]{8}/[rnbqkpRNBQKP1-8]{8}/[rnbqkpRNBQKP1-8]{8}/"
    r"[rnbqkpRNBQKP1-8]{8}/[rnbqkpRNBQKP1-8]{8}\s+[wb]\s+[KQkq-]+\s+[a-h0-8-]+)\b"
)


def _last_user_message(messages: list[dict[str, Any]]) -> dict[str, Any] | None:
    for m in reversed(messages):
        if m.get("role") == "user":
            return m
    return None


def last_user_board_context(messages: list[dict[str, Any]]) -> dict[str, Any] | None:
    """Latest user message `board_context` (before text suffix augmentation)."""
    m = _last_user_message(messages)
    if not m:
        return None
    bc = m.get("board_context")
    return bc if isinstance(bc, dict) else None


def extract_fen_from_coach_text(text: str) -> str | None:
    m = _FEN_IN_COACH_BLOCK.search(text)
    if m:
        return m.group(1).strip()
    for candidate in _FEN_LOOSE.findall(text):
        fen = candidate.strip()
        try:
            import chess

            chess.Board(fen)
            return fen
        except ValueError:
            continue
    return None


def moves_san_to_moves_text(moves_san: list[str]) -> str | None:
    if not moves_san:
        return None
    parts: list[str] = []
    move_num = 1
    for i in range(0, len(moves_san), 2):
        chunk = f"{move_num}. {moves_san[i]}"
        if i + 1 < len(moves_san):
            chunk += f" {moves_san[i + 1]}"
        parts.append(chunk)
        move_num += 1
    return " ".join(parts)


def authoritative_position(
    messages: list[dict[str, Any]],
    *,
    prepared_text: str | None = None,
) -> tuple[str | None, list[str], str | None]:
    """
    Return (fen, moves_san, moves_text) for the current user turn.

    Prefer structured board_context on the latest user message; fall back to coach-board
    markdown in the prepared user text.
    """
    text = prepared_text or ""
    if not text:
        m = _last_user_message(messages)
        text = str(m.get("content") or "") if m else ""

    bc = last_user_board_context(messages)
    fen: str | None = None
    moves_san: list[str] = []

    if bc:
        fen = str(bc.get("fen") or "").strip() or None
        raw_moves = bc.get("moves_san") or []
        if isinstance(raw_moves, list):
            moves_san = [str(x) for x in raw_moves if x]

    if not fen:
        fen = extract_fen_from_coach_text(text)

    moves_text: str | None = None
    try:
        import sys
        from pathlib import Path

        _theory = Path(__file__).resolve().parents[2] / "opening-theory"
        if _theory.is_dir() and str(_theory) not in sys.path:
            sys.path.insert(0, str(_theory))
        from search.position import extract_moves_query_from_user_text  # noqa: PLC0415

        moves_text = extract_moves_query_from_user_text(text)
    except Exception:
        moves_text = None

    if not moves_text and moves_san:
        moves_text = moves_san_to_moves_text(moves_san)

    return fen, moves_san, moves_text
