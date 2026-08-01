"""Coach- and API-facing pawn structure payloads (classify + structure RAG)."""

from __future__ import annotations

from typing import Any

from chessapp.analysis.enrichment.chess_structure.classifiers import analyze_position
from chessapp.analysis.enrichment.chess_structure.features_coach import position_features_for_coach
from chessapp.analysis.enrichment.chess_structure.theory import enrich_structure_hit, spec_for_id


def build_pawn_structure_payload(
    fen: str,
    *,
    query: str | None = None,
    top_n: int = 3,
    min_confidence: float = 0.55,
    max_prose_chars: int = 2800,
) -> dict[str, Any]:
    """Classify FEN and attach structure-theory excerpts (RAG over structures/)."""
    analysis = analyze_position(fen)
    raw_features = analysis.get("features") or {}
    position_features = position_features_for_coach(raw_features)
    raw_hits = analysis.get("structures") or []

    enriched: list[dict[str, Any]] = []
    for hit in raw_hits[: max(top_n, 1) * 2]:
        conf = float(hit.get("confidence", 0) or 0)
        if conf < min_confidence:
            continue
        enriched.append(
            enrich_structure_hit(
                hit,
                query=query,
                fen=fen,
                max_prose_chars=max_prose_chars,
            )
        )
        if len(enriched) >= top_n:
            break

    primary_id = analysis.get("primary_structure")
    primary_name = None
    if primary_id:
        spec = spec_for_id(primary_id)
        primary_name = spec.name if spec else primary_id

    rag_context = None
    rag_hit_count = 0
    if query and (enriched or primary_id):
        try:
            from chessapp.analysis.enrichment.chess_structure.search.retriever import search_structure_theory

            ids = [h["id"] for h in enriched if h.get("id")]
            if primary_id and primary_id not in ids:
                ids.insert(0, primary_id)
            rag = search_structure_theory(
                query.strip(),
                fen=fen,
                structure_ids=ids or None,
                top_k=5,
            )
            rag_context = rag.format_context(max_chars=4000)
            rag_hit_count = len(rag.hits)
        except Exception:
            rag_context = None

    structure_reply = (
        "When pawn_structure is present, add ## Pawn structure using primary_structure "
        "and theory_excerpt / structure_context_for_agent. Do not invent structure names."
    )
    features_reply = (
        "For position/plan questions (not full game review), add ## Position features using "
        "position_features.summary and position_features.compact only. Cite squares and files "
        "from that data; do not invent isolated/doubled/passed pawns. Named structures "
        "(IQP, Carlsbad, etc.) come only from primary_structure / structures, not from features alone."
    )

    return {
        "fen": fen,
        "position_features": position_features,
        "primary_structure": {
            "id": primary_id,
            "name": primary_name,
        }
        if primary_id
        else None,
        "structures": enriched,
        "structure_count": len(enriched),
        "structure_rag_hit_count": rag_hit_count,
        "structure_context_for_agent": rag_context,
        "reply_instructions": f"{structure_reply} {features_reply}",
    }
