"""Enrich analysis detail with imported-game user context for coach review."""

from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from chessapp.games.models import ImportedGame
from chessapp.insights.snapshot_user import resolve_user_color


def user_outcome_from_result(result: str | None, user_color: str) -> str | None:
    """Return win | loss | draw for the linked user, or None if unknown."""
    r = (result or "").strip()
    if user_color == "white":
        if r == "1-0":
            return "win"
        if r == "0-1":
            return "loss"
        if r == "1/2-1/2":
            return "draw"
    elif user_color == "black":
        if r == "0-1":
            return "win"
        if r == "1-0":
            return "loss"
        if r == "1/2-1/2":
            return "draw"
    return None


def user_result_label(result: str | None, user_color: str) -> str:
    outcome = user_outcome_from_result(result, user_color)
    if outcome == "win":
        return f"You won as {user_color.capitalize()}"
    if outcome == "loss":
        return f"You lost as {user_color.capitalize()}"
    if outcome == "draw":
        return f"Draw as {user_color.capitalize()}"
    if user_color in ("white", "black"):
        return f"You played {user_color.capitalize()} (result: {result or '?'})"
    return f"Result: {result or '?'}"


def played_by_from_position(position_after_move: dict[str, Any]) -> str | None:
    """
    Who made the move that led to this position.

    `side_to_move` is the player to move next; the last move was by the opposite side.
    """
    stm = str(position_after_move.get("side_to_move") or "").lower()
    if stm == "white":
        return "black"
    if stm == "black":
        return "white"
    return None


def enrich_analysis_detail_for_user(
    detail: dict[str, Any],
    game: ImportedGame,
    db: Session,
) -> dict[str, Any]:
    """Attach user_color, outcome, and metadata so coach tools never guess perspective."""
    out = dict(detail)
    user_color = resolve_user_color(db, game)
    result = str(out.get("result") or game.result or "")
    outcome = user_outcome_from_result(result, user_color)

    out["imported_game_id"] = game.id
    out["user_color"] = user_color
    out["user_outcome"] = outcome
    out["user_result_label"] = user_result_label(result, user_color)
    out["time_class"] = game.time_class
    out["time_control"] = game.time_control
    if game.played_at is not None:
        out["played_at"] = game.played_at.isoformat()
    return out
