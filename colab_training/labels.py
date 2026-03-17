"""Theme label normalization and vocabulary helpers."""

from __future__ import annotations

import json
from pathlib import Path

TACTICAL_LABELS: set[str] = {
    "mate", "fork", "pin", "skewer", "discoveredAttack", "discoveredCheck",
    "doubleCheck", "xRayAttack", "deflection", "attraction", "interference",
    "clearance", "capturingDefender", "intermezzo", "hangingPiece", "trappedPiece",
    "sacrifice", "promotion", "underPromotion", "enPassant",
}

NON_TACTICAL_DISCARD: set[str] = {
    "opening", "middlegame", "endgame", "short", "long", "veryLong",
    "advantage", "crushing", "equality", "master", "superGM", "masterVsMaster",
    "kingsideAttack", "queensideAttack", "defensiveMove", "advancedPawn",
    "oneMove", "zugzwang", "queenRookEndgame", "attackingF2F7", "castling",
}


def normalize_label(label: str) -> str | None:
    if not label or not label.strip():
        return None
    label = label.strip()
    if label.startswith("mateIn"):
        label = "mate"
    return label if label in TACTICAL_LABELS else None


def normalize_and_filter_themes(raw_themes: str, allowed: set[str]) -> list[str]:
    if raw_themes is None:
        return []
    out: list[str] = []
    seen: set[str] = set()
    for tok in str(raw_themes).split():
        tok = tok.strip()
        if not tok:
            continue
        norm = normalize_label(tok)
        if norm is None or norm not in allowed or norm in seen:
            continue
        out.append(norm)
        seen.add(norm)
    return out


def load_final_labels(path: Path) -> list[str]:
    with open(path, "r") as f:
        labels = json.load(f)
    if not isinstance(labels, list) or not all(isinstance(x, str) for x in labels):
        raise ValueError("final_labels.json must be a JSON list of strings")
    return labels


def build_label_vocab_from_list(labels: list[str]) -> dict[str, int]:
    return {label: i for i, label in enumerate(labels)}
