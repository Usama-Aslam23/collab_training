"""Resolve a dynamic player-data query spec from intake + user text."""

from __future__ import annotations

import os
from typing import Any

from chessapp.agent.prefetch_recipes import detect_opening_filter, library_limit
from chessapp.agent.query_constraints import (
    STRUCTURE_PHRASES,
    detect_color_filter,
    detect_game_limit,
    detect_structure_filter,
    detect_time_class,
    extract_query_constraints,
    query_scope_label,
    wants_split_by_color,
    wants_table,
    _text_has_any,
)


def _wants_combined_colors(text: str) -> bool:
    t = text.lower()
    return any(
        p in t
        for p in (
            "combined",
            "overall",
            "both colors together",
            "don't split",
            "do not split",
            "merged",
        )
    )


def default_group_by(text: str, intent: str) -> list[str]:
    t = text.lower()
    groups = ["opening", "variation", "structure", "opening_tree"]
    if not _text_has_any(text, STRUCTURE_PHRASES) and "structure" not in t:
        if intent not in ("study_planning", "recent_games_summary"):
            groups.remove("structure")
    seen: set[str] = set()
    out: list[str] = []
    for g in groups:
        if g not in seen:
            seen.add(g)
            out.append(g)
    return out


def resolve_player_data_spec(
    intake: dict[str, Any] | None,
    latest_user_text: str,
) -> dict[str, Any] | None:
    """
    Build a JSON spec for build_player_data_query / trainer_query_player_data.
    Returns None when this turn should not prefetch library aggregates.
    """
    if not intake:
        return None

    intent = str(intake.get("primary_intent") or "")
    scope = str(intake.get("position_scope") or "")
    if scope == "board_position":
        return None

    text = (latest_user_text or "").strip()
    if not text and intent not in ("study_planning", "recent_games_summary"):
        return None

    if intent == "game_review":
        return None

    if intent not in (
        "study_planning",
        "recent_games_summary",
        "general_coach",
        "prep_manage",
        "course_study",
        "account_setup",
    ):
        if intent in ("opening_advice", "position_plan"):
            return None

    qc = intake.get("query_constraints")
    if not isinstance(qc, dict):
        qc = extract_query_constraints(text, intake=intake)

    limit = int(qc.get("game_limit") or 0) or detect_game_limit(text) or library_limit()

    filters: dict[str, Any] = {}
    opening = qc.get("opening") or detect_opening_filter(text)
    if not opening:
        carry = intake.get("carry_forward") or {}
        if isinstance(carry, dict):
            opening = detect_opening_filter(str(carry.get("opening_name") or ""))
    if opening:
        filters["opening"] = opening

    structure = qc.get("structure_id") or detect_structure_filter(text)
    if structure:
        filters["structure_id"] = structure

    tc = qc.get("time_class") or detect_time_class(text)
    if tc:
        filters["time_class"] = tc

    color = qc.get("color") or detect_color_filter(text)
    if color:
        filters["color"] = color

    split = bool(qc.get("split_by_color")) or (
        wants_split_by_color(text, intake) and color is None
    )
    if intent in ("study_planning", "recent_games_summary") and color is None:
        if not _wants_combined_colors(text):
            split = True

    group_by = default_group_by(text, intent)
    if _text_has_any(text, STRUCTURE_PHRASES) and "structure" not in group_by:
        group_by.append("structure")

    include = ["performance", "study_queue", "player_report"]

    if qc.get("wants_table") or wants_table(text, intake):
        split = split or color is None
        if "opening_tree" not in group_by:
            group_by.append("opening_tree")

    if intent == "general_coach":
        library_signals = (
            opening,
            structure,
            tc,
            color,
            split,
            qc.get("full_library"),
            "game" in text.lower(),
            "opening" in text.lower(),
            "structure" in text.lower(),
            "study" in text.lower(),
            "weakness" in text.lower(),
            "stats" in text.lower(),
            "performance" in text.lower(),
            "synced" in text.lower(),
        )
        if not any(library_signals):
            return None

    return {
        "filters": filters,
        "limit": limit,
        "scope_label": query_scope_label(limit, filters),
        "min_games": int(os.environ.get("QUERY_MIN_GAMES", "3")),
        "group_by": group_by,
        "split_by_color": split,
        "include": include,
        "row_limit": int(os.environ.get("QUERY_ROW_LIMIT", "20")),
    }


def spec_to_tool_calls(spec: dict[str, Any] | None) -> list[tuple[str, dict[str, Any]]]:
    """Map a player-data spec to MCP tool invocations."""
    if not spec:
        return []
    return [("trainer_query_player_data", {"spec": spec})]
