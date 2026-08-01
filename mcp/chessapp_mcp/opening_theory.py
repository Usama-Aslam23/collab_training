"""Opening theory RAG retrieval for MCP / coach chat."""

from __future__ import annotations

import json
import sys
from pathlib import Path

_OPENING_THEORY = Path(__file__).resolve().parents[2] / "opening-theory"
if _OPENING_THEORY.is_dir() and str(_OPENING_THEORY) not in sys.path:
    sys.path.insert(0, str(_OPENING_THEORY))

from search.embeddings import ensure_openai_env  # noqa: E402
from search.position import coaching_hint_for_position  # noqa: E402
from search.retriever import format_hit_for_agent, get_index, search  # noqa: E402

ensure_openai_env()


def search_opening_theory_json(
    query: str,
    *,
    top_k: int = 3,
    conversation_messages: list[dict] | None = None,
) -> str:
    """Run retrieval and return JSON for MCP tools."""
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
        if result.query_type == "ambiguous_continuation":
            payload["context_for_agent"] = result.guidance or ""
        elif result.hits:
            payload["context_for_agent"] = "\n\n---\n\n".join(
                format_hit_for_agent(h) for h in result.hits
            )
        else:
            payload["context_for_agent"] = ""
        return json.dumps(payload, indent=2, ensure_ascii=False)
    except FileNotFoundError:
        return json.dumps(
            {
                "error": True,
                "detail": (
                    "Opening theory index not found. Run: "
                    "backend/.venv/bin/python scripts/parse_opening_theory_xml.py"
                ),
            },
            indent=2,
        )
    except Exception as e:
        return json.dumps({"error": True, "detail": str(e)}, indent=2)


def warmup_index() -> int:
    """Eager-load index; returns searchable record count."""
    idx = get_index()
    return len(idx.searchable)
