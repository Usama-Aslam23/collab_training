"""Server-side tool prefetch — dynamic query specs + game-fetch actions."""

from __future__ import annotations

import asyncio
import json
import os
from typing import Any, Awaitable, Callable

from chessapp.agent.prefetch_recipes import resolve_prefetch_recipe
from chessapp.agent.query_spec import resolve_player_data_spec, spec_to_tool_calls

ExecuteTool = Callable[..., Awaitable[str]]

POSITION_GROUNDING_TOOLS = frozenset(
    {
        "search_opening_theory",
        "analyze_pawn_structure",
        "search_structure_theory",
        "parse_line_position",
        "verify_opening_move",
    }
)


def prefetch_enabled() -> bool:
    raw = os.environ.get("INTAKE_PREFETCH_TOOLS", "true").strip().lower()
    return raw not in ("0", "false", "no", "off")


def _dedupe_key(name: str, args: dict[str, Any]) -> str:
    return json.dumps({"name": name, "args": args}, sort_keys=True, default=str)


def _latest_user_text(conversation_messages: list[dict[str, Any]] | None) -> str:
    if not conversation_messages:
        return ""
    for m in reversed(conversation_messages):
        if m.get("role") == "user" and isinstance(m.get("content"), str):
            return m["content"]
    return ""


def resolve_prefetch_plan(
    intake: dict[str, Any] | None,
    latest_user_text: str,
) -> tuple[str | None, list[tuple[str, dict[str, Any]]]]:
    """
    Choose prefetch actions: game-review fetches OR one dynamic player-data query spec.
    """
    if not intake:
        return None, []

    # Game review: keep explicit fetch recipes
    recipe_name, recipe_calls = resolve_prefetch_recipe(intake, latest_user_text)
    if recipe_name in ("latest_game_live", "library_game_pick"):
        return recipe_name, recipe_calls

    spec = resolve_player_data_spec(intake, latest_user_text)
    if spec:
        return "player_data_query", spec_to_tool_calls(spec)

    # Fallback: legacy recipe if spec resolver returned nothing
    if recipe_name and recipe_calls:
        return recipe_name, recipe_calls

    return None, []


async def prefetch_for_intake(
    intake: dict[str, Any] | None,
    client_id: str,
    *,
    execute_tool: ExecuteTool,
    conversation_messages: list[dict[str, Any]] | None = None,
    latest_user_text: str | None = None,
) -> list[tuple[str, dict[str, Any], str]]:
    """
    Run high-value tools before the first model turn.
    Returns (tool_name, arguments, result_json) tuples.
    """
    if not prefetch_enabled() or not intake:
        return []

    scope = str(intake.get("position_scope") or "")
    if scope == "board_position":
        return []

    text = (latest_user_text or _latest_user_text(conversation_messages)).strip()
    plan_name, tool_calls = resolve_prefetch_plan(intake, text)
    if plan_name:
        intake["prefetch_plan_applied"] = plan_name
        if plan_name == "player_data_query" and tool_calls:
            intake["prefetch_query_spec"] = tool_calls[0][1].get("spec")

    out: list[tuple[str, dict[str, Any], str]] = []
    seen: set[str] = set()

    async def _run_one(name: str, args: dict[str, Any]) -> tuple[str, dict[str, Any], str]:
        payload = dict(args)
        payload.setdefault("client_id", client_id)
        result = await execute_tool(
            name,
            payload,
            client_id=client_id,
            conversation_messages=conversation_messages,
        )
        return name, payload, result

    pending: list[tuple[str, dict[str, Any]]] = []
    for name, args in tool_calls:
        key = _dedupe_key(name, args)
        if key in seen:
            continue
        seen.add(key)
        pending.append((name, args))

    if pending:
        results = await asyncio.gather(*[_run_one(n, a) for n, a in pending])
        out.extend(results)

    preferred = intake.get("preferred_first_tools") or []
    intent = str(intake.get("primary_intent") or "")
    if isinstance(preferred, list):
        for name in preferred:
            if not isinstance(name, str):
                continue
            if name in POSITION_GROUNDING_TOOLS:
                continue
            if name in ("trainer_query_player_data", "trainer_query_performance"):
                continue
            fallback_args: dict[str, Any] = {"client_id": client_id}
            key = _dedupe_key(name, fallback_args)
            if key in seen:
                continue
            if intent == "game_review" and name == "trainer_fetch_latest_game" and plan_name:
                continue
            seen.add(key)
            name_r, args_r, result = await _run_one(name, fallback_args)
            out.append((name_r, args_r, result))
            break

    return out


def _coach_payload(tool_name: str, parsed: dict[str, Any]) -> dict[str, Any]:
    """Shrink tool results to coach-relevant fields before they hit the system prompt."""
    if tool_name == "trainer_query_player_data" and isinstance(parsed.get("coach_brief"), dict):
        return {"coach_brief": parsed["coach_brief"]}
    if tool_name == "trainer_get_player_report" and isinstance(parsed.get("coach_brief"), dict):
        return {"coach_brief": parsed["coach_brief"]}
    if tool_name == "trainer_get_intelligence_report":
        pr = parsed.get("player_report")
        if isinstance(pr, dict) and isinstance(pr.get("coach_brief"), dict):
            return {"coach_brief": pr["coach_brief"]}
    return parsed


def format_prefetch_for_system(prefetches: list[tuple[str, dict[str, Any], str]]) -> str | None:
    if not prefetches:
        return None
    blocks: list[Any] = []
    for name, args, raw in prefetches:
        try:
            parsed = json.loads(raw) if isinstance(raw, str) else raw
        except json.JSONDecodeError:
            parsed = {"raw": raw[:8000]}
        if isinstance(parsed, dict) and parsed.get("error"):
            blocks.append({"tool": name, "status": "error", "detail": parsed})
        else:
            payload = _coach_payload(name, parsed) if isinstance(parsed, dict) else parsed
            blocks.append({"tool": name, "result": payload})
    return json.dumps(blocks, indent=2, ensure_ascii=False)
