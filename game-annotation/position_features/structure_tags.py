"""Contextual structure tags with phase gating (doc.md §23 / Phase 6)."""

from __future__ import annotations

from typing import Any

import chess

from position_features.geometry import file_char, rank_num
from position_features.phase import extract_game_phase


def _tag(
    tag: str,
    side: str,
    *,
    confidence: float,
    evidence: list[str],
    applicable_phase: list[str],
) -> dict[str, Any]:
    return {
        "tag": tag,
        "side": side,
        "confidence": confidence,
        "evidence": evidence,
        "applicable_phase": applicable_phase,
    }


def _iqp_tags(pawn: dict[str, Any], phase: str) -> list[dict[str, Any]]:
    tags: list[dict[str, Any]] = []
    for side in ("white", "black"):
        isolated = pawn["isolated"][side]
        d_isolated = [sq for sq in isolated if file_char(sq) == "d"]
        if not d_isolated:
            continue
        sq = d_isolated[0]
        evidence = [f"isolated {side} pawn on {sq}"]
        if phase == "endgame":
            tags.append(
                _tag(
                    "isolated_pawn_endgame_weakness",
                    side,
                    confidence=0.85,
                    evidence=evidence + ["phase is endgame"],
                    applicable_phase=["endgame"],
                )
            )
        else:
            tags.append(
                _tag(
                    "iqp_structure",
                    side,
                    confidence=0.8,
                    evidence=evidence + [f"phase is {phase}"],
                    applicable_phase=["opening", "middlegame"],
                )
            )
    return tags


def _hanging_tags(pawn: dict[str, Any], phase: str) -> list[dict[str, Any]]:
    tags: list[dict[str, Any]] = []
    for side in ("white", "black"):
        pairs = pawn.get("hanging_pawn_pairs", {}).get(side) or []
        if not pairs:
            continue
        if phase == "endgame":
            continue  # hanging-pawn middlegame concept
        tags.append(
            _tag(
                "hanging_pawns_structure",
                side,
                confidence=0.75,
                evidence=[f"hanging pair(s): {', '.join(pairs)}"],
                applicable_phase=["opening", "middlegame"],
            )
        )
    return tags


def _passed_tags(pawn: dict[str, Any], phase: str) -> list[dict[str, Any]]:
    tags: list[dict[str, Any]] = []
    for side in ("white", "black"):
        passed = pawn["passed"][side]
        if not passed:
            continue
        squares = [p["square"] for p in passed]
        chains = pawn["chains"][side]
        protected = [
            p["square"]
            for p in passed
            if any(c["pawn"] == p["square"] and c["supported_by"] for c in chains)
        ]
        if protected:
            tags.append(
                _tag(
                    "protected_passed_pawn",
                    side,
                    confidence=0.9,
                    evidence=[f"protected passers: {', '.join(protected)}"],
                    applicable_phase=["middlegame", "endgame"],
                )
            )
        elif phase == "endgame":
            tags.append(
                _tag(
                    "passed_pawn_endgame",
                    side,
                    confidence=0.7,
                    evidence=[f"passed pawns: {', '.join(squares)}"],
                    applicable_phase=["endgame"],
                )
            )
    return tags


def _doubled_tags(pawn: dict[str, Any], phase: str) -> list[dict[str, Any]]:
    tags: list[dict[str, Any]] = []
    for side in ("white", "black"):
        groups = pawn["doubled"][side]
        if not groups:
            continue
        files = [g["file"] for g in groups]
        tag = (
            "doubled_pawns_endgame_weakness"
            if phase == "endgame"
            else "doubled_pawns"
        )
        tags.append(
            _tag(
                tag,
                side,
                confidence=0.7,
                evidence=[f"doubled on files: {', '.join(files)}"],
                applicable_phase=["endgame"] if phase == "endgame" else ["opening", "middlegame", "endgame"],
            )
        )
    return tags


def _closed_center_tag(pawn: dict[str, Any], phase: str) -> list[dict[str, Any]]:
    center = pawn.get("center") or {}
    if not center.get("locked"):
        return []
    return [
        _tag(
            "closed_center",
            "both",
            confidence=0.85,
            evidence=list(center.get("evidence") or ["central pawns locked"]),
            applicable_phase=["opening", "middlegame"],
        )
    ]


def extract_structure_tags(
    board: chess.Board,
    pawn_structure: dict[str, Any],
    *,
    phase: str | None = None,
) -> dict[str, Any]:
    """
    Contextual tags derived from raw pawn features + game phase.
    Does not replace the raw feature layer.
    """
    if phase is None:
        phase = extract_game_phase(board)["phase"]

    tags: list[dict[str, Any]] = []
    tags.extend(_iqp_tags(pawn_structure, phase))
    tags.extend(_hanging_tags(pawn_structure, phase))
    tags.extend(_passed_tags(pawn_structure, phase))
    tags.extend(_doubled_tags(pawn_structure, phase))
    tags.extend(_closed_center_tag(pawn_structure, phase))

    # Filter: keep tags whose applicable_phase includes current phase
    gated = [t for t in tags if phase in t["applicable_phase"]]
    gated.sort(key=lambda t: (-t["confidence"], t["tag"], t["side"]))
    return {
        "phase": phase,
        "tags": gated,
        "ungated_count": len(tags),
        "gated_count": len(gated),
    }
