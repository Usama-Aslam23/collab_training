"""Per-side game accuracy from centipawn loss (CAPS-style curve)."""

from __future__ import annotations

import math
from typing import Any


def cp_loss_to_accuracy(cp_loss: int) -> float:
    """Map centipawn loss on one move to 0–100 accuracy (Chess.com-style approximation)."""
    x = max(0, min(cp_loss, 1000))
    acc = 103.1668 * math.exp(-0.04354 * x) - 3.1669
    return round(max(0.0, min(100.0, acc)), 1)


def compute_accuracy(
    positions: list[dict[str, Any]],
    tags_by_gp: dict[int, dict[str, Any]],
) -> dict[str, float | None]:
    white_scores: list[float] = []
    black_scores: list[float] = []

    for i in range(1, len(positions)):
        gp_id = positions[i].get("game_position_id")
        tag = tags_by_gp.get(gp_id) if gp_id else None
        cp_loss = int(tag["cp_loss"]) if tag and tag.get("cp_loss") is not None else 0

        eval_before = positions[i - 1].get("eval_cp")
        eval_after = positions[i].get("eval_cp")
        if eval_before is None or eval_after is None:
            continue

        white_moved = positions[i].get("side_to_move") == "black"
        if cp_loss <= 0:
            move_acc = 100.0
        else:
            move_acc = cp_loss_to_accuracy(cp_loss)

        if white_moved:
            white_scores.append(move_acc)
        else:
            black_scores.append(move_acc)

    def avg(vals: list[float]) -> float | None:
        if not vals:
            return None
        return round(sum(vals) / len(vals), 1)

    white = avg(white_scores)
    black = avg(black_scores)
    all_scores = white_scores + black_scores
    overall = avg(all_scores)
    return {"white": white, "black": black, "overall": overall}
