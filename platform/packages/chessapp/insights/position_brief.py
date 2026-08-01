"""Coach-oriented position brief (structures + optional opening theory)."""

from __future__ import annotations

import re
from typing import Any


_OPENING_THEORY_HINTS = re.compile(
    r"\b(opening|repertoire|eco|variation|sicilian|caro|french|indian|gambit|"
    r"defense|defence|wikibooks|what should i play|best move|book move)\b",
    re.I,
)


def should_include_opening_theory(query: str | None, *, primary_intent: str | None = None) -> bool:
    """Opening RAG only when the question is opening-related, not pure structure/plan."""
    if primary_intent in ("opening_advice", "course_study"):
        return True
    if primary_intent in ("position_plan", "game_review", "study_planning", "recent_games_summary"):
        return False
    if not query or not query.strip():
        return False
    return bool(_OPENING_THEORY_HINTS.search(query))


def build_position_brief(
    fen: str,
    *,
    query: str | None = None,
    include_theory: bool | None = None,
    primary_intent: str | None = None,
) -> dict[str, Any]:
    from chessapp.analysis.services.pawn_structure_service import analyze_pawn_structure

    use_theory = (
        should_include_opening_theory(query, primary_intent=primary_intent)
        if include_theory is None
        else include_theory
    )

    structure = analyze_pawn_structure(fen, query=query or "", top_n=3)
    theory: list[dict[str, Any]] = []
    if use_theory and query:
        try:
            from chessapp.insights.knowledge.search.retriever import search

            theory = [h.to_dict() for h in search(query.strip(), top_k=3).hits]
        except Exception:
            theory = []

    primary = (structure.get("primary_structure") or {}) if isinstance(structure, dict) else {}
    primary_name = primary.get("name") or primary.get("id")
    lines: list[str] = []
    if primary_name:
        lines.append(f"Pawn structure: {primary_name}.")
    hits = structure.get("structures") or []
    if hits and not primary_name:
        names = [h.get("name") or h.get("id") for h in hits[:2] if isinstance(h, dict)]
        if names:
            lines.append(f"Structures: {', '.join(str(n) for n in names if n)}.")
    pf = structure.get("position_features") or {}
    if isinstance(pf, dict):
        for line in pf.get("summary") or []:
            if isinstance(line, str) and line.strip():
                lines.append(line.strip())
    if theory:
        titles = [t.get("title") or t.get("opening_name") for t in theory[:2]]
        titles = [str(t) for t in titles if t]
        if titles:
            lines.append(f"Opening theory: {'; '.join(titles)}.")

    return {
        "summary": " ".join(lines) if lines else "No structure or theory hits for this position.",
        "structure": structure,
        "theory_hits": theory,
        "included_opening_theory": use_theory,
    }
