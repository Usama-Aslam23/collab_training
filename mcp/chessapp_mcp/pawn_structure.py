"""Pawn structure classification and structure theory for coach / MCP."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

_REPO_ROOT = Path(__file__).resolve().parents[2]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from chess_structure.coach_payload import build_pawn_structure_payload  # noqa: E402


def analyze_pawn_structure_json(
    fen: str,
    *,
    query: str | None = None,
    top_n: int = 3,
    min_confidence: float = 0.55,
) -> str:
    payload = build_pawn_structure_payload(
        fen.strip(),
        query=query,
        top_n=top_n,
        min_confidence=min_confidence,
    )
    return json.dumps(payload, indent=2, ensure_ascii=False)


def search_structure_theory_json(
    query: str,
    *,
    fen: str | None = None,
    structure_ids: list[str] | None = None,
    top_k: int = 4,
) -> str:
    from chess_structure.search.retriever import search_structure_theory  # noqa: PLC0415

    result = search_structure_theory(
        query.strip(),
        fen=fen.strip() if fen else None,
        structure_ids=structure_ids,
        top_k=top_k,
    )
    return json.dumps(result.to_dict(), indent=2, ensure_ascii=False)


def pawn_structure_brief_for_fen(
    fen: str | None,
    *,
    query: str | None = None,
) -> dict[str, Any] | None:
    """Compact dict for coach prefetch; None if fen missing or invalid."""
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
