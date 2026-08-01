"""
Shared move evaluation: centipawn loss, winning-position dampening, and classification.

Used by move quality tagging and accuracy scoring so both apply the same rules.
"""

from __future__ import annotations

from typing import Any

from chessapp.analysis.core.config import settings


def normalize_uci(uci: str | None) -> str | None:
    if not uci:
        return None
    text = uci.strip().lower()
    return text or None


def is_engine_best_move(played_uci: str | None, best_uci: str | None) -> bool:
    played = normalize_uci(played_uci)
    best = normalize_uci(best_uci)
    if not played or not best:
        return False
    return played == best


def mover_advantage_cp(eval_before_white: int | None, *, white_moved: bool) -> int | None:
    """Positive means the side that just moved was already winning before the move."""
    if eval_before_white is None:
        return None
    return int(eval_before_white) if white_moved else -int(eval_before_white)


def raw_cp_loss(
    eval_before: int | None,
    eval_after: int | None,
    *,
    white_moved: bool,
) -> int | None:
    if eval_before is None or eval_after is None:
        return None
    if white_moved:
        loss = int(eval_before) - int(eval_after)
    else:
        loss = int(eval_after) - int(eval_before)
    return max(0, loss)


def effective_cp_loss(raw_loss: int, advantage: int | None) -> int:
    """
    Scale down cp loss when the mover was already decisively winning (or losing).

    At +500 cp advantage: full weight. By +1300 cp: ~15% weight (configurable floor).
    Symmetric for large disadvantages (swindle attempts in lost positions).
    """
    if raw_loss <= 0:
        return 0

    threshold = settings.DECIDED_ADVANTAGE_CP
    if advantage is None or abs(advantage) < threshold:
        return raw_loss

    sign = 1 if advantage > 0 else -1
    magnitude = abs(advantage)
    scale = max(
        settings.DECIDED_MIN_SCALE,
        1.0 - (magnitude - threshold) / settings.DECIDED_DAMPEN_RANGE_CP,
    )
    return int(raw_loss * scale)


def classify_error_tag(cp_loss: int) -> str | None:
    """Classify dampened centipawn loss into inaccuracy / mistake / blunder."""
    if cp_loss < 75:
        return None
    if cp_loss < 125:
        return "inaccuracy"
    if cp_loss < 275:
        return "mistake"
    return "blunder"


def classify_move(
    raw_loss: int,
    *,
    advantage: int | None = None,
    played_uci: str | None = None,
    best_uci: str | None = None,
) -> str | None:
    """
    Classify a single move.

    Returns ``best`` when the played move matches the engine top choice or is within
    ``BEST_MOVE_TOLERANCE_CP`` after dampening; otherwise an error tag or None.
    """
    if is_engine_best_move(played_uci, best_uci):
        return "best"

    eff = effective_cp_loss(raw_loss, advantage)
    if eff <= settings.BEST_MOVE_TOLERANCE_CP:
        return "best"
    return classify_error_tag(eff)


def analyze_move(
    positions: list[dict[str, Any]],
    index: int,
) -> dict[str, Any] | None:
    """
    Evaluate the move that reached ``positions[index]`` (index >= 1).

    Returns dict with raw_cp_loss, effective_cp_loss, tag_type, white_moved; or None.
    """
    if index < 1 or index >= len(positions):
        return None

    current = positions[index]
    previous = positions[index - 1]
    eval_before = previous.get("eval_cp")
    eval_after = current.get("eval_cp")
    if eval_before is None or eval_after is None:
        return None

    white_moved = current.get("side_to_move") == "black"
    raw = raw_cp_loss(eval_before, eval_after, white_moved=white_moved)
    if raw is None:
        return None

    advantage = mover_advantage_cp(int(eval_before), white_moved=white_moved)
    eff = effective_cp_loss(raw, advantage)
    tag_type = classify_move(
        raw,
        advantage=advantage,
        played_uci=current.get("move_uci"),
        best_uci=current.get("best_move_uci"),
    )

    return {
        "raw_cp_loss": raw,
        "effective_cp_loss": eff,
        "tag_type": tag_type,
        "white_moved": white_moved,
    }
