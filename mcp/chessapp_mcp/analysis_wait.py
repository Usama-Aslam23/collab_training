"""Poll trainer until Stockfish / insights analysis finishes."""

from __future__ import annotations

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


def build_coach_game_brief(detail: dict[str, Any]) -> dict[str, Any]:
    """
    Structured game report for the coach model — move-level facts, not generic summaries.
    """
    positions = detail.get("positions") or []
    insights = detail.get("insights") or {}

    mistakes: list[dict[str, Any]] = []
    critical_moments: list[dict[str, Any]] = []

    for i in range(1, len(positions)):
        p = positions[i]
        tag = p.get("tag_type")
        if tag not in ("blunder", "mistake", "inaccuracy"):
            continue
        prev = positions[i - 1]
        row = {
            "move_number": p.get("move_number"),
            "san": p.get("move_san"),
            "side": p.get("side_to_move"),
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

    critical_moments.sort(key=lambda x: int(x.get("cp_loss") or 0), reverse=True)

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
    for m in mistakes:
        ph = str(m.get("phase") or "unknown")
        mistakes_by_phase[ph] = mistakes_by_phase.get(ph, 0) + 1

    return {
        "opening_name": detail.get("opening_name") or opening.get("name"),
        "result": detail.get("result"),
        "white_player": detail.get("white_player"),
        "black_player": detail.get("black_player"),
        "eco": opening.get("eco"),
        "book_exit_move": opening.get("book_exit_move"),
        "book_exit_san": opening.get("book_exit_san"),
        "book_exit_class": opening.get("book_exit_class"),
        "variation_line_san": variation,
        "accuracy": accuracy,
        "mistake_totals": mistakes_sum,
        "mistakes_by_phase": mistakes_by_phase,
        "opening_end_move": phases.get("opening_end_move"),
        "endgame_start_move": phases.get("endgame_start_move"),
        "phase_segments": phase_segments,
        "tactical_top_motifs": tactical.get("top_motifs") or [],
        "tactical_highlights": (tactical.get("highlights") or [])[:8],
        "critical_moments": critical_moments[:8],
        "all_tagged_moves": mistakes[:24],
        "coach_notes": (
            "Explain each critical_moment with move number, SAN, cp_loss, best_move_san vs played, "
            "phase, and motifs. Reference book_exit if they left theory early. Tie advice to accuracy."
        ),
    }


def format_analysis_summary(detail: dict[str, Any]) -> dict[str, Any]:
    """Alias for coach tools — full structured brief."""
    return build_coach_game_brief(detail)
