"""Prefetch recipe definitions — tool bundles run before the coach's first reply."""

from __future__ import annotations

import os
from typing import Any

ToolCall = tuple[str, dict[str, Any]]

# --- trigger phrases (matched on lowercased user text) ---

FULL_LIBRARY_PHRASES = (
    "all synced",
    "all my games",
    "all games",
    "full library",
    "every game",
    "500 games",
    "500+",
    "synced games",
)

OPENING_STATS_PHRASES = (
    "opening stats",
    "opening statistics",
    "my openings",
    "openings have i",
    "repertoire stats",
    "repertoire performance",
    "win rate",
    "opening performance",
    "how did i do in",
    "areas of improvement",
    "areas to improve",
)

TABLE_PHRASES = (
    "table",
    "breakdown",
    "by variation",
    "variations of",
    "split",
)

DETAIL_CONTINUATION_PHRASES = (
    "no,",
    "no ",
    "not that",
    "give me a table",
    "show a table",
    "all games",
    "split white",
    "split black",
    "white and black",
    "as white",
    "as black",
    "more detail",
    "more details",
    "based on all",
)

STUDY_PHRASES = (
    "what should i study",
    "my weaknesses",
    "weaknesses",
    "how am i doing",
    "study plan",
    "what to work on",
)

OPENING_KEYWORDS: tuple[tuple[str, str], ...] = (
    ("sicilian", "sicilian"),
    ("caro-kann", "caro-kann"),
    ("caro kann", "caro-kann"),
    ("slav", "slav"),
    ("london system", "london"),
    ("london", "london"),
    ("french defense", "french"),
    ("french", "french"),
    ("ruy lopez", "ruy lopez"),
    ("spanish", "ruy lopez"),
    ("king's indian", "king's indian"),
    ("kings indian", "king's indian"),
    ("queen's gambit", "queen's gambit"),
    ("queens gambit", "queen's gambit"),
    ("nimzo", "nimzo"),
    ("grunfeld", "grunfeld"),
    ("grünfeld", "grunfeld"),
    ("catalan", "catalan"),
    ("english opening", "english"),
    ("italian game", "italian"),
    ("italian", "italian"),
    ("scandinavian", "scandinavian"),
    ("pirc", "pirc"),
    ("modern defense", "modern"),
    ("benoni", "benoni"),
    ("dutch", "dutch"),
    ("vienna", "vienna"),
    ("scotch", "scotch"),
)


def library_limit() -> int:
    raw = os.environ.get("PREFETCH_LIBRARY_LIMIT", "500").strip()
    try:
        return max(1, min(int(raw), 1000))
    except ValueError:
        return 500


def detect_opening_filter(text: str) -> str | None:
    t = text.lower()
    for phrase, filter_val in OPENING_KEYWORDS:
        if phrase in t:
            return filter_val
    return None


def _text_has_any(text: str, phrases: tuple[str, ...]) -> bool:
    t = text.lower()
    return any(p in t for p in phrases)


def wants_table(text: str, intake: dict[str, Any]) -> bool:
    if str(intake.get("reply_style") or "") == "review_report":
        return True
    return _text_has_any(text, TABLE_PHRASES)


def wants_full_library(text: str, intake: dict[str, Any]) -> bool:
    if str(intake.get("prefetch_scope") or "") == "full_library":
        return True
    return _text_has_any(text, FULL_LIBRARY_PHRASES)


def wants_color_split(text: str, intake: dict[str, Any]) -> bool:
    if str(intake.get("prefetch_scope") or "") in ("by_color", "full_library"):
        return True
    if _text_has_any(text, OPENING_STATS_PHRASES):
        return True
    if wants_table(text, intake):
        return True
    t = text.lower()
    if "as white" in t or "as black" in t or "white and black" in t:
        return True
    return False


def wants_continuation_detail(text: str, intake: dict[str, Any]) -> bool:
    if str(intake.get("prefetch_recipe") or "") == "continuation_more_detail":
        return True
    if str(intake.get("thread_relation") or "") != "continuation":
        return False
    return _text_has_any(text, DETAIL_CONTINUATION_PHRASES) or wants_table(text, intake)


def _perf(limit: int, **filters: Any) -> ToolCall:
    args: dict[str, Any] = {"limit": limit, "min_games": 3}
    for key, val in filters.items():
        if val is not None:
            args[key] = val
    return ("trainer_query_performance", args)


def recipe_study_overview(limit: int) -> list[ToolCall]:
    return [
        ("trainer_get_player_report", {"limit": limit}),
        _perf(limit),
    ]


def recipe_study_by_color(limit: int) -> list[ToolCall]:
    return [
        ("trainer_get_player_report", {"limit": limit}),
        _perf(limit),
        _perf(limit, color="white"),
        _perf(limit, color="black"),
    ]


def recipe_opening_focus(opening: str, limit: int) -> list[ToolCall]:
    return [
        _perf(limit, opening=opening),
        _perf(limit, opening=opening, color="white"),
        _perf(limit, opening=opening, color="black"),
        ("trainer_get_player_report", {"limit": min(limit, 100)}),
    ]


def recipe_latest_game_live() -> list[ToolCall]:
    return [
        (
            "trainer_fetch_latest_game",
            {"sync_from_platform": True, "analyze": True},
        ),
    ]


def recipe_library_game_pick() -> list[ToolCall]:
    return [
        ("trainer_fetch_games", {"limit": 30, "compact": True}),
        ("trainer_get_intelligence_report", {"limit": 20}),
    ]


def recipe_full_library_snapshot(limit: int) -> list[ToolCall]:
    return recipe_study_by_color(limit)


def resolve_prefetch_recipe(
    intake: dict[str, Any],
    latest_user_text: str,
) -> tuple[str | None, list[ToolCall]]:
    """
    Pick one prefetch recipe for this turn.
    Returns (recipe_name, tool_calls).
    """
    text = (latest_user_text or "").strip()
    intent = str(intake.get("primary_intent") or "")
    game_ref = str(intake.get("game_reference") or "")
    game_scope = str(intake.get("game_data_scope") or "")
    limit = library_limit()

    opening = detect_opening_filter(text) or str(
        (intake.get("carry_forward") or {}).get("opening_name") or ""
    ).strip().lower() or None
    if opening:
        opening = detect_opening_filter(opening) or opening.split(":")[0].strip()[:40]

    # --- game review ---
    if intent == "game_review":
        if game_ref == "latest_live" or game_scope == "live_sync":
            return "latest_game_live", recipe_latest_game_live()
        return "library_game_pick", recipe_library_game_pick()

    # --- opening-specific slice ---
    if opening and intent in ("study_planning", "recent_games_summary", "general_coach"):
        if _text_has_any(text, OPENING_STATS_PHRASES) or opening in text.lower():
            return "opening_focus", recipe_opening_focus(opening, limit)

    # --- continuation: user asked for table / all games / color split ---
    if wants_continuation_detail(text, intake):
        return "continuation_more_detail", recipe_study_by_color(limit)

    # --- library-wide stats ---
    if intent == "study_planning" and str(intake.get("prefetch_scope") or "") == "by_color":
        return "study_by_color", recipe_study_by_color(limit)

    if wants_full_library(text, intake) or (
        intent == "recent_games_summary" and _text_has_any(text, OPENING_STATS_PHRASES)
    ):
        return "full_library_snapshot", recipe_full_library_snapshot(limit)

    if intent == "study_planning":
        if wants_color_split(text, intake) or _text_has_any(text, OPENING_STATS_PHRASES):
            return "study_by_color", recipe_study_by_color(limit)
        if _text_has_any(text, STUDY_PHRASES):
            return "study_overview", recipe_study_overview(limit)
        return "study_overview", recipe_study_overview(limit)

    if intent == "recent_games_summary":
        if wants_color_split(text, intake):
            return "study_by_color", recipe_study_by_color(limit)
        return "full_library_snapshot", recipe_full_library_snapshot(limit)

    if _text_has_any(text, OPENING_STATS_PHRASES) or _text_has_any(text, STUDY_PHRASES):
        if wants_color_split(text, intake):
            return "study_by_color", recipe_study_by_color(limit)
        return "study_overview", recipe_study_overview(limit)

    return None, []
