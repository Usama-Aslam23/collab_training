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
from .intake_log import log_user_and_enriched_prompt, new_turn_id
from .prompt_intake import (
    IntakeRunResult,
    apply_normalized_user_message,
    format_intake_for_coach,
    run_prompt_intake,
    should_return_clarification,
)
from .coach_prompts import build_system_prompt, resolve_intent
from .intake_prefetch import format_prefetch_for_system, prefetch_for_intake
from .server import mcp

DEFAULT_MODEL = "gpt-4o-mini"
MAX_TOOL_ROUNDS = 10

# Omit rarely needed admin/sync tools from the default chat surface to save tokens.
_CHAT_TOOL_NAMES: frozenset[str] | None = None  # None = all tools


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


def _should_prefetch_opening_line(intake: dict[str, Any] | None) -> bool:
    """Opening RAG precompute — not for game-library intents unless board is in scope."""
    if intake is None:
        return True
    if str(intake.get("position_scope") or "") == "board_position":
        return True
    return resolve_intent(intake) in ("opening_advice", "position_plan", "general_coach")


def _should_prefetch_pawn_structure(intake: dict[str, Any] | None) -> bool:
    """Position grounding only — skip for game-library intents unless board is in scope."""
    if intake is None:
        return True
    intent = str(intake.get("primary_intent") or "")
    scope = str(intake.get("position_scope") or "")
    if scope == "board_position":
        return True
    if intent in ("game_review", "recent_games_summary", "study_planning", "prep_manage", "course_study"):
        return False
    return intent in ("opening_advice", "position_plan", "general_coach", "account_setup")


def _pawn_structure_for_coach(fen: str, user_query: str) -> dict[str, Any] | None:
    from .pawn_structure import pawn_structure_brief_for_fen  # noqa: PLC0415

    return pawn_structure_brief_for_fen(fen.strip(), query=user_query)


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
    intake: dict[str, Any] | None = None,
) -> tuple[str | None, str | None]:
    """
    Pre-compute position + pawn structure (and opening theory when a move list exists).
    Returns (moves_text_or_none, compact JSON) for the system prompt.
    """
    text = _last_user_text(messages)
    if not text:
        return None, None

    source_messages = raw_messages if raw_messages is not None else messages
    from .position_grounding import authoritative_position  # noqa: PLC0415

    fen, _moves_san, moves_text = authoritative_position(source_messages, prepared_text=text)
    if not fen and not moves_text:
        return None, None

    pos: dict[str, Any] = {}
    opening_payload: dict[str, Any] | None = None
    coach_brief: dict[str, Any] | None = None

    if moves_text and _should_prefetch_opening_line(intake):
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
    pawn_structure = None
    if resolved_fen and _should_prefetch_pawn_structure(intake):
        pawn_structure = _pawn_structure_for_coach(resolved_fen, text)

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
            "Position question: use position_features for ## Position features; use named structures "
            "only from primary_structure / structures. If structure_count is 0, do not label IQP/Carlsbad "
            "etc. Game review: use coach_brief from tools, not this block."
        )

    return moves_text, json.dumps(compact, indent=2, ensure_ascii=False)


def _latest_user_content(
    messages: list[dict[str, Any]],
    *,
    raw_messages: list[dict[str, Any]] | None = None,
) -> str:
    source = raw_messages if raw_messages is not None else messages
    if source and source[-1].get("role") == "user":
        return str(source[-1].get("content") or "")
    return ""


async def run_chat_turn(
    messages: list[dict[str, Any]],
    *,
    client_id: str,
    raw_messages: list[dict[str, Any]] | None = None,
    session_id: str | None = None,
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

    turn_id = new_turn_id()
    original_user_text = _latest_user_content(messages, raw_messages=raw_messages)
    intake_result = await run_prompt_intake(messages, raw_messages=raw_messages)
    intake = intake_result.intake
    log_user_and_enriched_prompt(
        turn_id=turn_id,
        client_id=client_id,
        session_id=session_id,
        user_prompt=original_user_text,
        intake=intake,
        skipped_reason=intake_result.skipped_reason,
        error=intake_result.error,
    )

    if intake and should_return_clarification(intake):
        clarifying = str(intake.get("clarifying_question") or "").strip()
        return {
            "message": {"role": "assistant", "content": clarifying},
            "tool_calls": [],
            "boards": [],
            "opening_theory_hits": [],
        }

    coach_messages = (
        apply_normalized_user_message(messages, intake) if intake else messages
    )

    moves_text, ground_json = await _auto_coach_grounding(
        coach_messages, raw_messages=raw_messages, intake=intake
    )

    prefetches = await prefetch_for_intake(
        intake,
        client_id,
        execute_tool=execute_tool,
        conversation_messages=coach_messages,
        latest_user_text=original_user_text,
    )
    prefetch_json = format_prefetch_for_system(prefetches)

    tool_log: list[dict[str, str]] = []
    tool_runs: list[tuple[str, dict[str, Any], str]] = []
    for name, args, raw in prefetches:
        tool_runs.append((name, args, raw))
        tool_log.append({"name": name, "status": "prefetch"})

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

    intake_block = format_intake_for_coach(intake) if intake else None
    transcript: list[dict[str, Any]] = [
        {
            "role": "system",
            "content": build_system_prompt(
                client_id,
                intake=intake,
                ground_json=ground_json,
                prefetch_json=prefetch_json,
                intake_block=intake_block,
            ),
        },
        *coach_messages,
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
                name, args, client_id=client_id, conversation_messages=coach_messages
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
