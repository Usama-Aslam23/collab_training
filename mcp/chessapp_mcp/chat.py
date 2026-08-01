"""
OpenAI chat orchestration over chessapp MCP tools.

Used by the Opening Trainer web UI (POST /api/chat) and can be invoked directly
for testing without MCP stdio transport.
"""

from __future__ import annotations

import json
import os
from copy import deepcopy
from typing import Any

from openai import AsyncOpenAI

from .board_attachments import extract_board_attachments
from .server import mcp

DEFAULT_MODEL = "gpt-4o-mini"
MAX_TOOL_ROUNDS = 10

# Omit rarely needed admin/sync tools from the default chat surface to save tokens.
_CHAT_TOOL_NAMES: frozenset[str] | None = None  # None = all tools

SYSTEM_PROMPT = """You are a chess improvement coach in the Opening Trainer app.

## Truth sources (strict order)
1. **Pre-computed position advice** in the system message (when present) — parsed position, pawn structure (FEN classifier + structure RAG), Wikibooks opening RAG when a move list exists, book/engine verification.
2. **Tool results** from this turn — opening theory search, game analysis, repertoire, intelligence report, etc.
3. Never invent FENs, move lists, statistics, game results, or opening names. If data is missing, say so and ask or call the right tool.

Do not mention tool or API names to the user; describe what you looked up in plain language.

When a tool accepts `client_id` and none was given, use the `client_id` from this system message.

## Opening theory & "what should I play"
Use the **opening theory search** tool for Wikibooks plans and variation names — not the Lichess stats tool for that job.

When **Pre-computed position advice** is attached:
- Follow `opening_coach_brief.reply_instructions`.
- Name the opening from `opening_coach_brief.opening` / `results_summary` / `context_for_agent` only.
- Recommend `main_recommendation`; plans from `plans`, `theory_excerpts`, and `pawn_structure`; alternatives only from `approved_moves`.
- When `pawn_structure` is present, name the familiar structure from `primary_structure` / `structures` only. Add **## Pawn structure** using `theory_excerpt` and `structure_context_for_agent`. If `structure_count` is 0, say no familiar pawn structure was detected — do not label the position IQP, Carlsbad, etc.
- For "what is the plan" / strategy questions on a coach-board or FEN position, lead with pawn structure when present, then plans for the side to move (`position.side_to_move`).
- Use `position.side_to_move` and `moves_text` for whose turn it is. Do not output raw FEN unless the user asks.
- Do not list every legal move, and do not recommend moves only because they are legal.
- "What to play after …" means that move is already in the line — advise the **next** player (`side_to_move`), not the player who just moved. Never call a move in `moves_applied_san` illegal.
- If `main_recommendation` is empty or `rag_hit_count` is 0, say theory is thin, call `search_opening_theory` or `verify_opening_move`, and avoid guessing.

When pre-compute is **not** attached: call `search_opening_theory` with the full move order (or anchored thread context) before giving concrete moves. Call `verify_opening_move` before presenting a move as best.

If `anchoring_required` or `query_type` is `ambiguous_continuation`, ask for the full line from move 1, a FEN, or the opening name — do not invent plans.

For a line board in the UI, call `parse_line_position` or search with the full move list.

## Position on the coach board (setup, game, or line)
When the **latest** user message includes **authoritative** coach-board FEN (and optional move list):
- Only the latest board position counts — ignore older board blocks in the thread.
- Use pre-computed `pawn_structure` and `position` first for plan questions.
- If there is a move list and opening theory is thin, call `search_opening_theory` with that list.
- Use `verify_opening_move` before recommending a move as best.
- Use `analyze_pawn_structure` or `search_structure_theory` only if pre-compute is missing.
- Do not ask the user to re-enter the position.

## Game review & study
Call tools before claims about the user's games or progress. Analysis tools may take time; on timeout, say so and suggest retry.

**Single-game review:** Use `coach_brief`, `summary`, and `critical_moments` from the tool. Every critique must cite a specific move (SAN + move number), eval loss, phase, or motif from that data. Cover opening/book, 2–4 turning points, accuracy, patterns. No vague advice without named moves.

**Cross-game habits:** Also use the intelligence report and link recurring patterns.

**Study planning:** Intelligence report + study queue + weak moves / review-due tools.

## Chess prep (saved lines)
The user can save personal repertoire lines for later training (separate from published courses).
- **List/read:** `prep_list_lines`, `prep_get_line` — include moves and per-step comments when discussing a line.
- **Add/update:** `prep_create_line`, `prep_update_line` with a `tree` (branches at each position), or `prep_import_pgn` (multi-variation PGN).
- **Export:** `prep_export_pgn` when the user wants PGN text.
- **Training:** `prep_opening_state` for drill state; suggest they open **Prep → Train** in the app after saving.
- Use `client_id` from this message for all prep tools.

## Reply format (Markdown)
Default: short opening summary, then `##` sections. No full-message code fences.

**Opening / repertoire questions** — use:
- ## Recommendation (one main move for the side to move)
- ## Pawn structure (when `pawn_structure` is in pre-compute — RAG over structures/ corpus)
- ## Plans (piece placement, typical follow-ups from opening + structure theory)
- ## Alternatives (short; only verified / approved lines)

**Game reviews** — use:
- ## Opening & book (if relevant)
- ## Critical moments (table: Move | Played | Best | Loss (cp) | Phase | Notes)
- ## Accuracy / ## Patterns / ## What to study next as needed
- Tables for stats; **bold** critical moves; link game URLs when available.

Be friendly and actionable. Match depth to the question — concise for a single move, deeper for full game reviews.

When discussing a specific game or study line, load PGN or line moves so the UI can show a board."""


def _chat_tool_names() -> frozenset[str] | None:
    global _CHAT_TOOL_NAMES
    if _CHAT_TOOL_NAMES is not None:
        return _CHAT_TOOL_NAMES
    raw = os.environ.get("CHAT_TOOL_NAMES", "").strip()
    if not raw or raw.lower() == "all":
        return None
    return frozenset(n.strip() for n in raw.split(",") if n.strip())


def _sanitize_schema_node(node: Any) -> Any:
    if not isinstance(node, dict):
        return node
    out: dict[str, Any] = {}
    for key, value in node.items():
        if key in ("title", "default"):
            continue
        if key == "anyOf" and isinstance(value, list):
            non_null = [v for v in value if isinstance(v, dict) and v.get("type") != "null"]
            if len(non_null) == 1:
                merged = _sanitize_schema_node(non_null[0])
                if isinstance(merged, dict):
                    out.update(merged)
                continue
        out[key] = _sanitize_schema_node(value) if isinstance(value, (dict, list)) else value
    if isinstance(out.get("properties"), dict):
        out["properties"] = {
            k: _sanitize_schema_node(v) for k, v in out["properties"].items()
        }
    return out


def build_openai_tools() -> list[dict[str, Any]]:
    allowed = _chat_tool_names()
    tools: list[dict[str, Any]] = []
    for name, tool in sorted(mcp._tool_manager._tools.items()):
        if allowed is not None and name not in allowed:
            continue
        params = _sanitize_schema_node(deepcopy(tool.parameters or {}))
        if params.get("type") != "object":
            params = {"type": "object", "properties": {}}
        params.setdefault("properties", {})
        params.setdefault("required", [])
        tools.append(
            {
                "type": "function",
                "function": {
                    "name": name,
                    "description": (tool.description or name)[:1024],
                    "parameters": params,
                },
            }
        )
    return tools


async def execute_tool(
    name: str,
    arguments: dict[str, Any],
    *,
    client_id: str,
    conversation_messages: list[dict[str, Any]] | None = None,
) -> str:
    tool = mcp._tool_manager._tools.get(name)
    if tool is None:
        return json.dumps({"error": True, "detail": f"Unknown tool: {name}"})
    args = dict(arguments)
    if "client_id" in (tool.parameters or {}).get("properties", {}):
        if not args.get("client_id"):
            args["client_id"] = client_id
    try:
        if name == "search_opening_theory":
            from .opening_theory import search_opening_theory_json

            return search_opening_theory_json(
                str(args.get("query", "")),
                top_k=int(args.get("top_k", 3)),
                conversation_messages=conversation_messages,
            )
        if tool.is_async:
            result = await tool.fn(**args)
        else:
            result = tool.fn(**args)
        return result if isinstance(result, str) else json.dumps(result, indent=2)
    except Exception as e:
        return json.dumps({"error": True, "detail": str(e)})


def _openai_client() -> AsyncOpenAI:
    key = os.environ.get("OPENAI_API_KEY", "").strip()
    if not key:
        raise RuntimeError("OPENAI_API_KEY is not configured")
    return AsyncOpenAI(api_key=key)


def chat_model() -> str:
    return os.environ.get("CHAT_MODEL", DEFAULT_MODEL).strip() or DEFAULT_MODEL


def _last_user_text(messages: list[dict[str, Any]]) -> str:
    for m in reversed(messages):
        if m.get("role") == "user" and isinstance(m.get("content"), str):
            return m["content"]
    return ""


def _pawn_structure_for_coach(fen: str, user_query: str) -> dict[str, Any] | None:
    from .pawn_structure import pawn_structure_brief_for_fen  # noqa: PLC0415

    raw_ps = pawn_structure_brief_for_fen(fen.strip(), query=user_query)
    if not raw_ps:
        return None
    if raw_ps.get("structures") or raw_ps.get("primary_structure"):
        return raw_ps
    return raw_ps


def _position_dict_from_fen(fen: str) -> dict[str, Any]:
    import chess

    board = chess.Board(fen.strip())
    return {
        "fen": fen.strip(),
        "side_to_move": "white" if board.turn == chess.WHITE else "black",
        "ok": True,
    }


async def _auto_coach_grounding(
    messages: list[dict[str, Any]],
    *,
    raw_messages: list[dict[str, Any]] | None = None,
) -> tuple[str | None, str | None]:
    """
    Pre-compute position + pawn structure (and opening theory when a move list exists).
    Returns (moves_text_or_none, compact JSON) for the system prompt.
    """
    import sys
    from pathlib import Path

    text = _last_user_text(messages)
    if not text:
        return None, None

    source_messages = raw_messages if raw_messages is not None else messages
    from .position_grounding import authoritative_position  # noqa: PLC0415

    fen, _moves_san, moves_text = authoritative_position(source_messages, prepared_text=text)
    if not fen and not moves_text:
        return None, None

    _theory = Path(__file__).resolve().parents[2] / "opening-theory"
    if _theory.is_dir() and str(_theory) not in sys.path:
        sys.path.insert(0, str(_theory))

    pos: dict[str, Any] = {}
    opening_payload: dict[str, Any] | None = None
    coach_brief: dict[str, Any] | None = None

    if moves_text:
        from .opening_theory import search_opening_theory_json  # noqa: PLC0415

        raw = search_opening_theory_json(
            moves_text,
            top_k=3,
            conversation_messages=messages,
        )
        try:
            opening_payload = json.loads(raw)
        except json.JSONDecodeError:
            opening_payload = None
        if opening_payload and not opening_payload.get("error"):
            pos = dict(opening_payload.get("position") or {})
            pos.pop("legal_moves_san", None)
            from .opening_coach_brief import build_opening_coach_brief  # noqa: PLC0415

            coach_brief = await build_opening_coach_brief(moves_text, opening_payload)

    if not pos.get("fen") and fen:
        if moves_text:
            from .line_position import parse_line_position_json  # noqa: PLC0415

            try:
                parsed = json.loads(parse_line_position_json(moves_text))
                if parsed.get("ok") and parsed.get("fen"):
                    pos = {
                        "fen": parsed["fen"],
                        "side_to_move": parsed.get("side_to_move"),
                        "moves_applied_san": parsed.get("moves_applied_san"),
                        "coaching_hint": parsed.get("coaching_hint"),
                    }
            except json.JSONDecodeError:
                pos = _position_dict_from_fen(fen)
        else:
            pos = _position_dict_from_fen(fen)

    resolved_fen = str(pos.get("fen") or fen or "").strip()
    pawn_structure = _pawn_structure_for_coach(resolved_fen, text) if resolved_fen else None

    if not resolved_fen and not pawn_structure and not coach_brief:
        return moves_text, None

    compact: dict[str, Any] = {
        "grounding_kind": "opening_line" if moves_text and coach_brief else "position",
        "moves_text": moves_text,
        "position": pos or None,
        "pawn_structure": pawn_structure,
    }
    if coach_brief:
        compact["opening_coach_brief"] = coach_brief
    if opening_payload:
        compact["coaching_hint"] = opening_payload.get("coaching_hint") or pos.get("coaching_hint")
        compact["position_note"] = opening_payload.get("position_note")
        compact["query_type"] = opening_payload.get("query_type")
        compact["rag_hit_count"] = opening_payload.get("hit_count", 0)
        compact["theory_lines_for_verify"] = (opening_payload.get("theory_lines_for_verify") or [])[:8]
        ctx = opening_payload.get("context_for_agent") or ""
        if isinstance(ctx, str) and ctx.strip():
            compact["context_for_agent"] = ctx[:6000]
        results = opening_payload.get("results") or opening_payload.get("hits") or []
        if results:
            compact["results_summary"] = [
                {
                    "title": r.get("title") or r.get("name"),
                    "moves_san": r.get("moves_san") or r.get("line"),
                    "eco_codes": r.get("eco_codes"),
                }
                for r in results[:3]
                if isinstance(r, dict)
            ]
    elif pawn_structure:
        compact["reply_instructions"] = (
            "Answer plan/strategy questions using pawn_structure when structure_count > 0. "
            "If structure_count is 0, state that no familiar pawn structure was detected, "
            "then give general piece-play advice only if grounded in tools — do not invent a structure name."
        )

    return moves_text, json.dumps(compact, indent=2, ensure_ascii=False)


def _system_prompt_with_grounding(
    client_id: str,
    ground_json: str | None,
) -> str:
    base = f"{SYSTEM_PROMPT}\n\nclient_id: {client_id}"
    if not ground_json:
        return base
    return (
        f"{base}\n\n"
        "## Pre-computed position advice (authoritative for this turn)\n"
        "Already parsed and retrieved — use this block first. "
        "Follow `opening_coach_brief.reply_instructions`, `pawn_structure.reply_instructions`, "
        "and top-level `reply_instructions` when present. "
        "Do not contradict `position` or invent data not shown here.\n\n"
        f"{ground_json}\n"
    )


async def run_chat_turn(
    messages: list[dict[str, Any]],
    *,
    client_id: str,
    raw_messages: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """
    Run one user turn: may invoke multiple tool rounds, then return assistant text.

    `messages` must be OpenAI-style dicts (role/content). System prompt is prepended.
    Returns { "message": { "role": "assistant", "content": "..." }, "tool_calls": [...] }.
    """
    client = _openai_client()
    model = chat_model()
    tools = build_openai_tools()
    if not tools:
        raise RuntimeError("No chat tools registered")

    moves_text, ground_json = await _auto_coach_grounding(
        messages, raw_messages=raw_messages
    )
    tool_log: list[dict[str, str]] = []
    tool_runs: list[tuple[str, dict[str, Any], str]] = []
    if ground_json:
        if moves_text:
            tool_runs.append(
                (
                    "search_opening_theory",
                    {"query": moves_text, "top_k": 3, "_server_prefetch": True},
                    ground_json,
                )
            )
            tool_log.append({"name": "search_opening_theory", "status": "prefetch"})
        else:
            tool_runs.append(
                (
                    "analyze_pawn_structure",
                    {"position": "prefetch", "_server_prefetch": True},
                    ground_json,
                )
            )
            tool_log.append({"name": "analyze_pawn_structure", "status": "prefetch"})

    transcript: list[dict[str, Any]] = [
        {"role": "system", "content": _system_prompt_with_grounding(client_id, ground_json)},
        *messages,
    ]
    provider_username = os.environ.get("CHAT_PROVIDER_USERNAME", "").strip() or None

    for _ in range(MAX_TOOL_ROUNDS):
        response = await client.chat.completions.create(
            model=model,
            messages=transcript,
            tools=tools,
            tool_choice="auto",
        )
        choice = response.choices[0]
        msg = choice.message
        if not msg.tool_calls:
            content = msg.content or ""
            boards = extract_board_attachments(
                tool_runs, provider_username=provider_username
            )
            opening_theory_hits: list[dict[str, Any]] = []
            for name, _args, raw in reversed(tool_runs):
                if name != "search_opening_theory":
                    continue
                try:
                    payload = json.loads(raw) if isinstance(raw, str) else {}
                except json.JSONDecodeError:
                    payload = {}
                results = payload.get("results")
                if not isinstance(results, list):
                    continue
                for r in results:
                    if not isinstance(r, dict):
                        continue
                    opening_theory_hits.append(
                        {
                            "id": r.get("id"),
                            "title": r.get("title") or r.get("name"),
                            "eco_codes": r.get("eco_codes") or [],
                            "match_kind": r.get("match_kind"),
                            "score": r.get("score"),
                            "line": r.get("line") or r.get("moves_san"),
                            "source": r.get("source"),
                            "also_reachable_via": r.get("also_reachable_via") or [],
                            "parent_context": r.get("parent_context"),
                        }
                    )
                break
            return {
                "message": {"role": "assistant", "content": content},
                "tool_calls": tool_log,
                "boards": boards,
                "opening_theory_hits": opening_theory_hits,
            }

        assistant_entry: dict[str, Any] = {
            "role": "assistant",
            "content": msg.content or "",
            "tool_calls": [
                {
                    "id": tc.id,
                    "type": "function",
                    "function": {
                        "name": tc.function.name,
                        "arguments": tc.function.arguments,
                    },
                }
                for tc in msg.tool_calls
            ],
        }
        transcript.append(assistant_entry)

        for tc in msg.tool_calls:
            fn = tc.function
            name = fn.name
            try:
                args = json.loads(fn.arguments or "{}")
            except json.JSONDecodeError:
                args = {}
            result = await execute_tool(
                name, args, client_id=client_id, conversation_messages=messages
            )
            tool_log.append({"name": name, "status": "ok"})
            tool_runs.append((name, args, result))
            transcript.append(
                {
                    "role": "tool",
                    "tool_call_id": tc.id,
                    "content": result[:120_000],
                }
            )

    return {
        "message": {
            "role": "assistant",
            "content": "I hit the tool call limit for this turn. Please ask a narrower question.",
        },
        "tool_calls": tool_log,
        "boards": extract_board_attachments(tool_runs, provider_username=provider_username),
    }
