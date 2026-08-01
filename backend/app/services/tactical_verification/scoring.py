"""
Merge engine sequence detections with model probabilities into a confidence score.
"""
from __future__ import annotations

# Tier bases: strict engine rules weigh higher than heuristic tier 3
TIER_ENGINE_WEIGHT = {1: 0.62, 2: 0.48, 3: 0.34}

MODEL_SUPPORT_FLOOR = 0.32
MODEL_STRONG = 0.55
BOOST_SUPPORT = 0.18
BOOST_STRONG = 0.12


def compute_confidence(
    *,
    tier: int,
    model_probability: float | None,
) -> float:
    base = TIER_ENGINE_WEIGHT.get(tier, 0.4)
    if model_probability is None:
        return min(1.0, base)
    conf = base
    if model_probability >= MODEL_SUPPORT_FLOOR:
        conf += BOOST_SUPPORT * min(1.0, model_probability)
    if model_probability >= MODEL_STRONG:
        conf += BOOST_STRONG
    return min(1.0, conf)


def model_agreed(model_probability: float | None, *, min_p: float = MODEL_SUPPORT_FLOOR) -> bool:
    return model_probability is not None and model_probability >= min_p
