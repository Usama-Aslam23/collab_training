"""Pawn structure classification and structure theory for coach / MCP."""

from __future__ import annotations

import json
from typing import Any

from chessapp.analysis.enrichment.chess_structure.coach_payload import build_pawn_structure_payload


def analyze_pawn_structure_json(
    fen: str,
    *,
    query: str | None = None,
    top_n: int = 3,
    min_confidence: float = 0.55,
) -> str:
    payload = build_pawn_structure_payload(
        fen.strip(),
        query=query or "",
        top_n=top_n,
        min_confidence=min_confidence,
    )
    return json.dumps(payload, indent=2, default=str)


def search_structure_theory_json(
    query: str,
    *,
    fen: str | None = None,
    structure_ids: list[str] | None = None,
    top_k: int = 4,
) -> str:
    from chessapp.analysis.enrichment.chess_structure.search.retriever import search_structure_theory

    result = search_structure_theory(
        query.strip(),
        fen=fen.strip() if fen else None,
        structure_ids=structure_ids,
        top_k=top_k,
    )
    return json.dumps(result.to_dict(), indent=2, default=str)


def pawn_structure_brief_for_fen(
    fen: str | None,
    *,
    query: str | None = None,
) -> dict[str, Any] | None:
    if not fen or not str(fen).strip():
        return None
    try:
        import chess

        chess.Board(fen.strip())
    except ValueError:
        return None
    return build_pawn_structure_payload(
        fen.strip(),
        query=query,
        top_n=2,
        min_confidence=0.55,
    )
