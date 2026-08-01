"""Deterministic extraction of library-query constraints from user text."""

from __future__ import annotations

import os
import re
from typing import Any

from chessapp.agent.prefetch_recipes import (
    TABLE_PHRASES,
    detect_opening_filter,
    library_limit,
)

STRUCTURE_PHRASES = (
    "pawn structure",
    "pawn structures",
    "structure performance",
    "structure breakdown",
    "carlsbad",
    "isolani",
    "isolated pawn",
    "dragon formation",
    "hanging pawn",
)

TIME_CLASS_PHRASES: tuple[tuple[str, str], ...] = (
    ("rapid", "rapid"),
    ("blitz", "blitz"),
    ("bullet", "bullet"),
    ("daily", "daily"),
    ("classical", "classical"),
)

FULL_LIBRARY_PHRASES = (
    "all synced",
    "all my games",
    "all games",
    "full library",
    "every game",
    "500 games",
    "synced games",
)

LIBRARY_STATS_PHRASES = (
    "summary of",
    "summary of my",
    "performance",
    "win rate",
    "winning percentage",
    "opening analysis",
    "opening breakdown",
    "opening stats",
    "opening statistics",
    "how am i doing",
    "how did i do",
    "stats for",
    "statistics",
    "breakdown",
    "mistake analysis",
)

CONTINUATION_REFINE_PHRASES = (
    "give me a table",
    "show a table",
    "show me a table",
    "in a table",
    "split by color",
    "white and black",
    "as white",
    "as black",
    "more detail",
    "all games",
    "based on all",
    "no,",
)

_LIMIT_PATTERNS = (
    re.compile(r"\blast\s+(\d{1,4})\b", re.I),
    re.compile(r"\bpast\s+(\d{1,4})\b", re.I),
    re.compile(r"\b(\d{1,4})\s+(?:rapid|blitz|bullet|classical|daily)\s+games?\b", re.I),
    re.compile(r"\b(\d{1,4})\s+games?\b", re.I),
)


def _text_has_any(text: str, phrases: tuple[str, ...]) -> bool:
    t = text.lower()
    return any(p in t for p in phrases)


def detect_game_limit(text: str) -> int | None:
    for pat in _LIMIT_PATTERNS:
        m = pat.search(text)
        if m:
            n = int(m.group(1))
            if 1 <= n <= 1000:
                return n
    return None


def detect_time_class(text: str) -> str | None:
    t = text.lower()
    for phrase, val in TIME_CLASS_PHRASES:
        if phrase in t:
            return val
    return None


def detect_structure_filter(text: str) -> str | None:
    t = text.lower()
    if "carlsbad" in t:
        return "carlsbad"
    if "isolani" in t or "isolated pawn" in t:
        return "isolani"
    if "dragon" in t and "sicilian" not in t:
        return "dragon"
    if "hanging pawn" in t:
        return "hanging_pawns"
    if "slav formation" in t or ("slav" in t and "structure" in t):
        return "slav_formation"
    return None


def detect_color_filter(text: str) -> str | None:
    t = text.lower()
    if "as white" in t or "with white" in t:
        return "white"
    if "as black" in t or "with black" in t:
        return "black"
    return None


def wants_full_library(text: str) -> bool:
    return _text_has_any(text, FULL_LIBRARY_PHRASES)


def wants_table(text: str, intake: dict[str, Any] | None = None) -> bool:
    if intake and str(intake.get("reply_style") or "") == "review_report":
        return True
    return _text_has_any(text, TABLE_PHRASES)


def wants_split_by_color(text: str, intake: dict[str, Any] | None = None) -> bool:
    scope = str((intake or {}).get("prefetch_scope") or "")
    if scope in ("by_color", "full_library"):
        return True
    if wants_table(text, intake):
        return True
    t = text.lower()
    if "white and black" in t:
        return True
    if "split" in t and "color" in t:
        return True
    if "opening" in t and any(w in t for w in ("stats", "performance", "repertoire")):
        return True
    if "structure" in t and any(w in t for w in ("performance", "breakdown", "stats")):
        return True
    return False


def looks_like_library_stats(text: str) -> bool:
    t = text.lower()
    if detect_game_limit(text) is not None:
        return True
    if _text_has_any(t, LIBRARY_STATS_PHRASES):
        return True
    if "games" in t and any(
        w in t for w in ("summary", "stats", "performance", "analysis", "breakdown", "rapid", "blitz")
    ):
        return True
    return False


def is_continuation_refine(text: str) -> bool:
    t = text.lower().strip()
    return any(p in t for p in CONTINUATION_REFINE_PHRASES) or (
        len(t.split()) <= 10 and any(w in t for w in ("table", "split", "black", "white", "detail"))
    )


def query_scope_label(limit: int, filters: dict[str, Any]) -> str:
    parts: list[str] = []
    tc = filters.get("time_class")
    if tc:
        parts.append(str(tc).capitalize())
    color = filters.get("color")
    if color:
        parts.append(f"as {color}")
    opening = filters.get("opening")
    if opening:
        parts.append(f"opening ~{opening}")
    parts.append(f"last {limit} analyzed game(s)")
    return " · ".join(parts)


def extract_query_constraints(
    latest_text: str,
    *,
    intake: dict[str, Any] | None = None,
    thread_text: str = "",
) -> dict[str, Any]:
    """
    Parse filters and presentation hints from latest message + prior user thread.

    Latest message wins for explicit overrides; thread fills gaps on continuations.
    """
    latest = (latest_text or "").strip()
    thread = (thread_text or "").strip()
    combined = f"{thread}\n{latest}".strip() if thread else latest

    full_lib = wants_full_library(latest) or (
        bool(thread) and wants_full_library(thread) and not detect_game_limit(latest)
    )

    game_limit = detect_game_limit(latest) or detect_game_limit(thread)
    if game_limit is None and full_lib:
        game_limit = library_limit()
    elif game_limit is None:
        game_limit = None  # resolved later via library_limit() in spec builder

    time_class = detect_time_class(latest) or detect_time_class(thread)
    color = detect_color_filter(latest) or detect_color_filter(thread)
    opening = detect_opening_filter(latest) or detect_opening_filter(thread)
    if not opening and intake:
        carry = intake.get("carry_forward") or {}
        if isinstance(carry, dict):
            opening = detect_opening_filter(str(carry.get("opening_name") or ""))

    structure_id = detect_structure_filter(latest) or detect_structure_filter(thread)

    split = wants_split_by_color(latest, intake) or (
        bool(thread) and wants_split_by_color(thread, intake) and color is None
    )
    table = wants_table(latest, intake) or (bool(thread) and wants_table(thread, intake))

    return {
        "game_limit": game_limit,
        "time_class": time_class,
        "color": color,
        "opening": opening,
        "structure_id": structure_id,
        "split_by_color": split and color is None,
        "wants_table": table,
        "full_library": full_lib,
    }
