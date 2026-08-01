"""Opening theory RAG retrieval for agent / coach chat."""

from __future__ import annotations

import json

from chessapp.insights.knowledge.search.embeddings import ensure_openai_env
from chessapp.insights.knowledge.search.position import coaching_hint_for_position
from chessapp.insights.knowledge.search.retriever import format_hit_for_agent, get_index, search

ensure_openai_env()


def search_opening_theory_json(
    query: str,
    *,
    top_k: int = 3,
    conversation_messages: list[dict] | None = None,
) -> str:
    try:
        result = search(query, top_k=top_k, conversation_messages=conversation_messages)
        payload = result.to_dict()
        if result.position:
            pos = result.position
            payload["position_note"] = (
                f"Authoritative position after parsed moves: fen={pos['fen']}; "
                f"side_to_move={pos['side_to_move']}. "
                "Use this FEN (or pass the same move list as moves_text to verify_opening_move) — "
                "never invent a different FEN. "
                "Theory move lists are in results/hits and theory_lines_for_verify."
            )
            hint = coaching_hint_for_position(pos, user_query=query) or pos.get("coaching_hint")
            if hint:
                payload["coaching_hint"] = hint
        return json.dumps(payload, indent=2, default=str)
    except Exception as e:
        return json.dumps({"error": str(e), "hits": []})


def format_theory_hits_for_prompt(hits: list) -> str:
    return "\n\n".join(format_hit_for_agent(h) for h in hits[:5])
