"""Inject coach side-board position into user messages for the LLM."""

from __future__ import annotations

from typing import Any

import chess


def _format_moves_line(moves_san: list[str]) -> str:
    if not moves_san:
        return "(starting position — no moves played yet on the setup board)"
    parts: list[str] = []
    move_num = 1
    for i in range(0, len(moves_san), 2):
        chunk = f"{move_num}. {moves_san[i]}"
        if i + 1 < len(moves_san):
            chunk += f" {moves_san[i + 1]}"
        parts.append(chunk)
        move_num += 1
    return " ".join(parts)


def board_context_is_meaningful(board_context: dict[str, Any]) -> bool:
    """Ignore default start position with no moves — user did not set up a position."""
    moves = board_context.get("moves_san") or []
    if not isinstance(moves, list):
        moves = []
    if moves:
        return True
    fen = str(board_context.get("fen") or "").strip()
    if not fen:
        return False
    try:
        return chess.Board(fen) != chess.Board()
    except ValueError:
        return True


def board_context_suffix(board_context: dict[str, Any]) -> str:
    fen = str(board_context.get("fen") or "").strip()
    if not fen:
        return ""
    moves = board_context.get("moves_san") or []
    if not isinstance(moves, list):
        moves = []
    moves_san = [str(m) for m in moves if m]
    line = _format_moves_line(moves_san)
    label = board_context.get("label") or "Coach board"
    return (
        "\n\n---\n"
        f"**{label} (authoritative — answer about this position)**\n"
        f"- FEN: `{fen}`\n"
        f"- Move list: {line}\n"
        "The user set this position on the coach board. Pre-compute includes pawn-structure "
        "classification and teaching excerpts for this FEN when a familiar structure matches. "
        "For plan questions, use that structure theory first. Use `search_opening_theory` with the "
        "move list when present, `verify_opening_move` for candidate moves, and engine/theme tools "
        "on this FEN when useful. Do not ask them to re-enter the position.\n"
    )


def _last_user_board_context_index(messages: list[dict[str, Any]]) -> int | None:
    """Index of the latest user message that carries board_context (current board)."""
    last: int | None = None
    for i, m in enumerate(messages):
        bc = m.get("board_context")
        if m.get("role") == "user" and isinstance(bc, dict) and board_context_is_meaningful(bc):
            last = i
    return last


def prepare_messages_for_coach(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Return OpenAI-style messages; augment only the latest user board_context."""
    board_idx = _last_user_board_context_index(messages)
    prepared: list[dict[str, Any]] = []
    for i, m in enumerate(messages):
        role = m.get("role")
        content = str(m.get("content") or "")
        if i == board_idx:
            bc = m.get("board_context")
            if isinstance(bc, dict):
                content = content + board_context_suffix(bc)
        prepared.append({"role": role, "content": content})
    return prepared
