"""Tactical motifs via ChessGrammar (game_theme_integration)."""

from __future__ import annotations

from collections import Counter
from typing import Any

from sqlalchemy.orm import Session

from chessapp.analysis.services.game_insights.move_numbers import ply_to_move_number
from chessapp.analysis.services.position_themes import attach_themes_to_positions
from chessapp.analysis.services.chessgrammar_queue import pending_count_for_positions


def _merge_mistake_tags(
    positions: list[dict[str, Any]],
    tags_by_gp: dict[int, dict[str, Any]],
) -> None:
    for p in positions:
        tag = tags_by_gp.get(p.get("game_position_id"))
        p["tag_type"] = tag["tag_type"] if tag else None
        p["cp_loss"] = tag["cp_loss"] if tag else None


def enrich_tactical_motifs(
    session: Session,
    positions: list[dict[str, Any]],
    tags_by_gp: dict[int, dict[str, Any]],
) -> dict[str, Any]:
    """
    Call ChessGrammar POST /extract for engine-flagged moves; return game-level summary.
    Mutates positions with per-move ``themes`` (same as GET ?include_themes=true).
    """
    _merge_mistake_tags(positions, tags_by_gp)
    attach_themes_to_positions(session, positions, fetch_missing=True)

    gp_ids = [int(p["game_position_id"]) for p in positions[1:] if p.get("game_position_id")]
    pending = pending_count_for_positions(session, gp_ids)

    motif_counts: Counter[str] = Counter()
    highlights: list[dict[str, Any]] = []

    for p in positions:
        themes = p.get("themes") or []
        if not themes:
            continue
        ply = int(p.get("ply_number") or 0)
        for t in themes:
            motif = str(t.get("motif") or "").strip()
            if motif:
                motif_counts[motif] += 1
        move = ply_to_move_number(ply)
        if move is None:
            continue
        highlights.append(
            {
                "move": move,
                "san": p.get("move_san") or p.get("move_uci"),
                "tag_type": p.get("tag_type"),
                "motifs": [str(t.get("motif")) for t in themes[:4]],
            }
        )

    return {
        "top_motifs": [{"motif": m, "count": c} for m, c in motif_counts.most_common(6)],
        "themed_move_count": len(highlights),
        "highlights": highlights[:10],
        "pending_requests": pending,
        "status": "pending" if pending > 0 else "complete",
    }
