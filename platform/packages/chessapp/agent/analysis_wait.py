"""Poll trainer until Stockfish / insights analysis finishes."""

from __future__ import annotations

import asyncio
import os
import time
from typing import Any

from .client import TrainerClient


def analysis_wait_timeout() -> float:
    return float(os.environ.get("ANALYSIS_WAIT_TIMEOUT_SECONDS", "600"))


def analysis_poll_interval() -> float:
    return float(os.environ.get("ANALYSIS_POLL_INTERVAL_SECONDS", "4"))


def _analysis_ready(raw: dict[str, Any]) -> bool:
    if (raw.get("status") or "").lower() != "ready":
        return False
    detail = raw.get("detail")
    return isinstance(detail, dict) and bool(detail.get("positions") or detail.get("insights"))


def _resolve_user_color(detail: dict[str, Any], provider_username: str | None = None) -> str:
    uc = str(detail.get("user_color") or "").lower()
    if uc in ("white", "black"):
        return uc
    if provider_username:
        u = provider_username.strip().lower()
        w = str(detail.get("white_player") or "").lower()
        b = str(detail.get("black_player") or "").lower()
        if u and u == w:
            return "white"
        if u and u == b:
            return "black"
    return "unknown"


def _user_outcome(result: str | None, user_color: str) -> str | None:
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


def _played_by(position_after_move: dict[str, Any]) -> str | None:
    stm = str(position_after_move.get("side_to_move") or "").lower()
    if stm == "white":
        return "black"
    if stm == "black":
        return "white"
    return None


async def wait_for_game_analysis(
    tc: TrainerClient,
    client_id: str,
    game_id: int,
    *,
    timeout: float | None = None,
    poll_interval: float | None = None,
    start_if_needed: bool = True,
) -> dict[str, Any]:
    """
    Block until GET /api/profile/games/{id}/analysis returns ready (or error/timeout).
    Starts analysis via POST /analyze when status is pending.
    """
    params = tc.client_params(client_id)
    deadline = time.monotonic() + (timeout if timeout is not None else analysis_wait_timeout())
    interval = poll_interval if poll_interval is not None else analysis_poll_interval()
    started = False
    last: dict[str, Any] = {"status": "unknown"}

    while time.monotonic() < deadline:
        last = await tc.get_json(
            "GET",
            f"/api/profile/games/{game_id}/analysis",
            params=params,
            timeout=60.0,
        )
        if not isinstance(last, dict):
            last = {"status": "error", "message": "Invalid analysis response"}
            break

        status = (last.get("status") or "").lower()
        if status == "ready" and _analysis_ready(last):
            return last
        if status == "error":
            return last

        if start_if_needed and status == "pending" and not started:
            await tc.get_json(
                "POST",
                f"/api/profile/games/{game_id}/analyze",
                params={**params, "rerun": False},
                timeout=60.0,
            )
            started = True
        elif start_if_needed and status == "running":
            started = True

        await asyncio.sleep(interval)

    return {
        "status": "timeout",
        "detail": last.get("detail"),
        "message": (
            f"Analysis did not finish within {int(timeout or analysis_wait_timeout())}s. "
            "Try again shortly or open the game in the Games tab."
        ),
        "last_status": last.get("status"),
    }


def build_coach_game_brief(
    detail: dict[str, Any],
    *,
    provider_username: str | None = None,
) -> dict[str, Any]:
    """
    Structured game report for the coach model — move-level facts from the USER's perspective.
    """
    positions = detail.get("positions") or []
    insights = detail.get("insights") or {}
    user_color = _resolve_user_color(detail, provider_username)
    result = str(detail.get("result") or "")
    user_outcome = detail.get("user_outcome") or _user_outcome(result, user_color)

    mistakes: list[dict[str, Any]] = []
    critical_moments: list[dict[str, Any]] = []
    user_critical_moments: list[dict[str, Any]] = []
    opponent_critical_moments: list[dict[str, Any]] = []

    for i in range(1, len(positions)):
        p = positions[i]
        tag = p.get("tag_type")
        if tag not in ("blunder", "mistake", "inaccuracy"):
            continue
        prev = positions[i - 1]
        played_by = _played_by(p)
        is_user_move = played_by == user_color if user_color in ("white", "black") else None

        row = {
            "move_number": p.get("move_number"),
            "san": p.get("move_san"),
            "played_by": played_by,
            "is_user_move": is_user_move,
            "tag": tag,
            "cp_loss": p.get("cp_loss"),
            "phase": p.get("phase"),
            "eval_before_cp": prev.get("eval_cp"),
            "eval_after_cp": p.get("eval_cp"),
            "best_move_san": p.get("best_move_san"),
            "best_move_uci": p.get("best_move_uci"),
            "motifs": [
                str(t.get("motif"))
                for t in (p.get("themes") or [])
                if isinstance(t, dict) and t.get("motif")
            ],
        }
        mistakes.append(row)
        if tag in ("blunder", "mistake"):
            critical_moments.append(row)
            if is_user_move is True:
                user_critical_moments.append(row)
            elif is_user_move is False:
                opponent_critical_moments.append(row)

    critical_moments.sort(key=lambda x: int(x.get("cp_loss") or 0), reverse=True)
    user_critical_moments.sort(key=lambda x: int(x.get("cp_loss") or 0), reverse=True)
    opponent_critical_moments.sort(key=lambda x: int(x.get("cp_loss") or 0), reverse=True)

    opening = insights.get("opening") or {}
    phases = insights.get("phases") or {}
    mistakes_sum = insights.get("mistakes") or {}
    accuracy = insights.get("accuracy") or {}
    tactical = insights.get("tactical_motifs") or {}

    variation = opening.get("variation_line_san") or []
    if isinstance(variation, list) and len(variation) > 14:
        variation = variation[:14] + ["…"]

    phase_segments = phases.get("segments") or []
    mistakes_by_phase: dict[str, int] = {}
    user_mistakes_by_phase: dict[str, int] = {}
    for m in mistakes:
        ph = str(m.get("phase") or "unknown")
        mistakes_by_phase[ph] = mistakes_by_phase.get(ph, 0) + 1
        if m.get("is_user_move"):
            user_mistakes_by_phase[ph] = user_mistakes_by_phase.get(ph, 0) + 1

    user_accuracy = None
    if isinstance(accuracy, dict) and user_color in ("white", "black"):
        user_accuracy = accuracy.get(user_color)

    if user_color == "white":
        user_result_label = detail.get("user_result_label") or (
            "You won as White" if user_outcome == "win"
            else "You lost as White" if user_outcome == "loss"
            else "Draw as White" if user_outcome == "draw"
            else f"You played White (result: {result})"
        )
    elif user_color == "black":
        user_result_label = detail.get("user_result_label") or (
            "You won as Black" if user_outcome == "win"
            else "You lost as Black" if user_outcome == "loss"
            else "Draw as Black" if user_outcome == "draw"
            else f"You played Black (result: {result})"
        )
    else:
        user_result_label = detail.get("user_result_label") or f"Result: {result}"

    return {
        "user_color": user_color,
        "user_outcome": user_outcome,
        "user_result_label": user_result_label,
        "opening_name": detail.get("opening_name") or opening.get("name"),
        "result": result,
        "white_player": detail.get("white_player"),
        "black_player": detail.get("black_player"),
        "time_class": detail.get("time_class"),
        "time_control": detail.get("time_control"),
        "played_at": detail.get("played_at"),
        "eco": opening.get("eco"),
        "book_exit_move": opening.get("book_exit_move"),
        "book_exit_san": opening.get("book_exit_san"),
        "book_exit_class": opening.get("book_exit_class"),
        "variation_line_san": variation,
        "accuracy": accuracy,
        "user_accuracy": user_accuracy,
        "mistake_totals": mistakes_sum,
        "mistakes_by_phase": mistakes_by_phase,
        "user_mistakes_by_phase": user_mistakes_by_phase,
        "opening_end_move": phases.get("opening_end_move"),
        "endgame_start_move": phases.get("endgame_start_move"),
        "phase_segments": phase_segments,
        "tactical_top_motifs": tactical.get("top_motifs") or [],
        "tactical_highlights": (tactical.get("highlights") or [])[:8],
        "critical_moments": user_critical_moments[:8],
        "user_critical_moments": user_critical_moments[:8],
        "opponent_critical_moments": opponent_critical_moments[:8],
        "all_tagged_moves": [m for m in mistakes if m.get("is_user_move")][:24],
        "reply_instructions": (
            f"Perspective: user_color={user_color}. {user_result_label}. "
            "Critique ONLY moves where is_user_move is true — those are the user's mistakes. "
            "Motifs on a row are tactics the user missed on their turn (from the position before they moved). "
            "Do NOT describe opponent-only blunders as the user's errors. "
            "For 0-1 results: Black won; for 1-0: White won — never invert this."
        ),
        "coach_notes": (
            "Use user_critical_moments for the review table. Each row: move_number, SAN played_by=user, "
            "cp_loss, best_move_san vs played, phase, motifs. Reference book_exit if they left theory early."
        ),
    }


def format_analysis_summary(detail: dict[str, Any], **kwargs: Any) -> dict[str, Any]:
    """Alias for coach tools — full structured brief."""
    return build_coach_game_brief(detail, **kwargs)
