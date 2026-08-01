"""Per-side game accuracy from centipawn loss (CAPS-style curve)."""

from __future__ import annotations

import math
from typing import Any

from chessapp.analysis.core.config import settings
from chessapp.analysis.services.game_insights.phases import phase_at_ply
from chessapp.analysis.services.move_eval import (
    analyze_move,
    is_engine_best_move,
)


def cp_loss_to_accuracy(cp_loss: int) -> float:
    """Map centipawn loss on one move to 0–100 accuracy (Chess.com-style approximation)."""
    x = max(0, min(cp_loss, 1000))
    acc = 103.1668 * math.exp(-0.04354 * x) - 3.1669
    return round(max(0.0, min(100.0, acc)), 1)


def move_accuracy_score(
    *,
    effective_cp_loss: int,
    tag_type: str | None,
    played_uci: str | None,
    best_uci: str | None,
) -> float:
    """
    Per-move accuracy aligned with mistake tags.

    - Engine top choice (or within tolerance): 100%.
    - Inaccuracy+ (≥75 cp dampened loss): Chess.com-style CAPS curve.
    - Minor losses (11–74 cp): gentle slope so small eval noise is not 100% nor
      as harsh as full CAPS (eval-swing loss overcounts vs true move loss).
    """
    if is_engine_best_move(played_uci, best_uci):
        return 100.0
    if effective_cp_loss <= settings.BEST_MOVE_TOLERANCE_CP:
        return 100.0
    if effective_cp_loss >= 75:
        return cp_loss_to_accuracy(effective_cp_loss)

    # 11–74 cp: linear 96 → 62 (minor inaccuracy band)
    minor_span = 75 - settings.BEST_MOVE_TOLERANCE_CP - 1
    t = (effective_cp_loss - settings.BEST_MOVE_TOLERANCE_CP - 1) / minor_span
    return round(96.0 - t * 34.0, 1)


def compute_accuracy(
    positions: list[dict[str, Any]],
    tags_by_gp: dict[int, dict[str, Any]] | None = None,
) -> dict[str, float | None]:
    """Average CAPS-style accuracy per side; uses dampened cp loss for every move."""
    _ = tags_by_gp  # kept for call-site compatibility; accuracy no longer reads tags only
    white_scores: list[float] = []
    black_scores: list[float] = []

    for i in range(1, len(positions)):
        result = analyze_move(positions, i)
        if result is None:
            continue

        current = positions[i]
        eff = int(result["effective_cp_loss"])
        move_acc = move_accuracy_score(
            effective_cp_loss=eff,
            tag_type=result["tag_type"],
            played_uci=current.get("move_uci"),
            best_uci=current.get("best_move_uci"),
        )

        if result["white_moved"]:
            white_scores.append(move_acc)
        else:
            black_scores.append(move_acc)

    def avg(vals: list[float]) -> float | None:
        if not vals:
            return None
        return round(sum(vals) / len(vals), 1)

    white = avg(white_scores)
    black = avg(black_scores)
    return {"white": white, "black": black, "overall": None}


def compute_accuracy_by_phase(
    positions: list[dict[str, Any]],
    phases: dict[str, Any],
) -> dict[str, dict[str, float | None]]:
    """Average move accuracy per side within opening, middlegame, and endgame."""
    buckets: dict[str, dict[str, list[float]]] = {
        "opening": {"white": [], "black": []},
        "middlegame": {"white": [], "black": []},
        "endgame": {"white": [], "black": []},
    }

    for i in range(1, len(positions)):
        result = analyze_move(positions, i)
        if result is None:
            continue

        current = positions[i]
        ply = int(current.get("ply_number") or i)
        phase = str(current.get("phase") or "").strip().lower()
        if not phase:
            phase = phase_at_ply(phases, ply)
        if phase not in buckets:
            phase = "middlegame"

        eff = int(result["effective_cp_loss"])
        move_acc = move_accuracy_score(
            effective_cp_loss=eff,
            tag_type=result["tag_type"],
            played_uci=current.get("move_uci"),
            best_uci=current.get("best_move_uci"),
        )
        side = "white" if result["white_moved"] else "black"
        buckets[phase][side].append(move_acc)

    def side_avg(vals: list[float]) -> float | None:
        if not vals:
            return None
        return round(sum(vals) / len(vals), 1)

    return {
        phase: {"white": side_avg(scores["white"]), "black": side_avg(scores["black"])}
        for phase, scores in buckets.items()
    }
