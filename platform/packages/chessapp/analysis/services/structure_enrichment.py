"""Per-position pawn structure classification (local, no RAG)."""

from __future__ import annotations

import logging
from typing import Any

logger = logging.getLogger(__name__)


def enrich_game_position_structures(positions: list[dict[str, Any]]) -> None:
    """Attach structure_ids and primary_structure_id to each position dict in place."""
    from chessapp.analysis.enrichment.chess_structure.classifiers import analyze_position

    for p in positions:
        fen = (p.get("fen") or "").strip()
        if not fen:
            p.setdefault("structure_ids", [])
            p["primary_structure_id"] = None
            continue
        try:
            result = analyze_position(fen)
            hits = result.get("structures") or []
            p["structure_ids"] = [str(h["id"]) for h in hits if h.get("id")]
            primary = result.get("primary_structure")
            p["primary_structure_id"] = str(primary) if primary else None
        except Exception:
            logger.debug("structure enrich failed ply=%s", p.get("ply_number"), exc_info=True)
            p["structure_ids"] = []
            p["primary_structure_id"] = None
