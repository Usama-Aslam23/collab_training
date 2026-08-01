"""
Prompt intake router — classifies the latest user turn using prior chat text only.

No prior assistant boards or tool_calls; optional board_context on the latest user message.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from typing import Any

DEFAULT_INTAKE_MODEL = "gpt-4o-mini"
MAX_THREAD_MESSAGES = 12
MAX_MESSAGE_CHARS = 4_000

INTAKE_SYSTEM_PROMPT = """You are the prompt intake router for Opening Trainer's chess coach.

Read the conversation thread (role + content only) and the latest user message.
Output STRICT JSON only. Do NOT answer chess questions or invent facts.

## Outputs you must set

### thread_relation
- continuation: same subject as the active conversation (follow-ups, pronouns, narrowing)
- new_request: new task or topic change; do not assume prior subject
- partial_shift: related but new subtask (e.g. game review → "what opening was that?")

### position_scope
- board_position: user asks about the coach board position (plans, moves, "here")
- off_board: games, sync, prep list, study plan, account, general — not the visible board
- ambiguous: unclear; prefer needs_clarification if board_context exists but text is vague

### game_data_scope (when games matter)
- live_sync: pull from Chess.com/Lichess — "latest", "last game", "just played", "sync", "fetch"
- cache_only: games already in the app — list/review without demanding fresh sync
- either: both acceptable
- not_applicable: not a game question

### game_reference (text only — users never provide internal ids)
- latest_live: newest game from linked account
- cached_library: browse/list/review imported games
- descriptive: identify by opponent, date, opening name in words
- none: not about a specific game

### primary_intent
opening_advice | position_plan | game_review | recent_games_summary | study_planning |
prep_manage | course_study | account_setup | general_coach

Intent disambiguation:
- recent_games_summary: cross-game stats — "summary of last N games", win rate, opening tables,
  performance breakdown, "how am I doing" with numbers (not a single game review)
- study_planning: what to work on — weaknesses, study plan, motifs, structures to drill
- game_review: ONE specific game — blunders, critical moments, "review my last game"

### preferred_first_tools
Up to 3 MCP tool names from this list only:
trainer_fetch_latest_game, trainer_fetch_games, trainer_sync_and_fetch_games,
trainer_get_game_analysis, trainer_summarize_recent_openings,
trainer_get_intelligence_report, trainer_get_player_report, trainer_query_performance,
trainer_query_player_data,
trainer_get_review_due, trainer_get_weak_moves,
search_opening_theory, verify_opening_move, parse_line_position,
analyze_pawn_structure, search_structure_theory,
prep_list_lines, prep_get_line, prep_create_line, prep_import_pgn,
trainer_list_courses, trainer_get_line, trainer_opening_state

## Thread continuity (text only)
Compare latest message to prior messages in `thread`:
- continuation: "more", "why?", "what about the endgame?", "that blunder", "move 23",
  pronouns when prior assistant clearly established a subject
- new_request: "analyze my last game", "sync", new opening, "instead", "different question"
- If thread is empty, thread_relation must be new_request

When continuation: carry_forward.topic_summary describes the subject from chat text only.
Do NOT put game_id or FEN in carry_forward unless quoted in thread or board_context.

## Board vs games
- board_context on latest user message + plan/move/here language → board_position
- Game/sync language → off_board even if board_context is present unless user ties them in words

## Rewriting
normalized_user_text: only safe formatting (e.g. standardize a move list). Otherwise null.
Do not change meaning or add moves.

## Clarification
needs_clarification=true with one short clarifying_question when:
- ambiguous continuation ("that game") but thread does not identify which game
- ambiguous position question with no moves/FEN in thread or board_context

Return JSON matching the schema. No markdown outside JSON."""

INTAKE_JSON_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "thread_relation": {
            "type": "string",
            "enum": ["continuation", "new_request", "partial_shift"],
        },
        "continuation_confidence": {"type": "number"},
        "confidence": {"type": "number"},
        "primary_intent": {
            "type": "string",
            "enum": [
                "opening_advice",
                "position_plan",
                "game_review",
                "recent_games_summary",
                "study_planning",
                "prep_manage",
                "course_study",
                "account_setup",
                "general_coach",
            ],
        },
        "position_scope": {
            "type": "string",
            "enum": ["board_position", "off_board", "ambiguous"],
        },
        "game_data_scope": {
            "type": "string",
            "enum": ["live_sync", "cache_only", "either", "not_applicable"],
        },
        "game_reference": {
            "type": "string",
            "enum": ["latest_live", "cached_library", "descriptive", "none"],
        },
        "needs_clarification": {"type": "boolean"},
        "clarifying_question": {"type": ["string", "null"]},
        "normalized_user_text": {"type": ["string", "null"]},
        "routing_notes": {"type": "string"},
        "preferred_first_tools": {
            "type": "array",
            "items": {"type": "string"},
        },
        "reply_style": {
            "type": "string",
            "enum": ["concise", "detailed", "review_report"],
        },
        "ignore_prior_context": {"type": "boolean"},
        "active_topic": {
            "type": "object",
            "additionalProperties": False,
            "properties": {
                "kind": {"type": "string"},
                "summary": {"type": "string"},
            },
            "required": ["kind", "summary"],
        },
        "carry_forward": {
            "type": "object",
            "additionalProperties": False,
            "properties": {
                "topic_summary": {"type": ["string", "null"]},
                "phase_focus": {"type": ["string", "null"]},
                "opening_name": {"type": ["string", "null"]},
                "entities_mentioned": {
                    "type": "array",
                    "items": {"type": "string"},
                },
            },
            "required": ["topic_summary", "phase_focus", "opening_name", "entities_mentioned"],
        },
    },
    "required": [
        "thread_relation",
        "continuation_confidence",
        "confidence",
        "primary_intent",
        "position_scope",
        "game_data_scope",
        "game_reference",
        "needs_clarification",
        "clarifying_question",
        "normalized_user_text",
        "routing_notes",
        "preferred_first_tools",
        "reply_style",
        "ignore_prior_context",
        "active_topic",
        "carry_forward",
    ],
}

_LIVE_SYNC_PHRASES = (
    "last game",
    "latest game",
    "most recent",
    "newest game",
    "just played",
    "sync my",
    "sync games",
    "fetch my",
    "pull my",
    "import my",
    "refresh my games",
    "game i just",
)

_CACHE_GAME_PHRASES = (
    "imported games",
    "games i have",
    "already synced",
    "in my library",
    "list my games",
    "recent games",
)

_CONTINUATION_PHRASES = (
    "what about",
    "how about",
    "tell me more",
    "go deeper",
    "more detail",
    "that game",
    "that blunder",
    "that mistake",
    "that line",
    "why did i",
    "move ",
    "and the",
    "also the",
)

_NEW_REQUEST_PHRASES = (
    "instead",
    "actually",
    "different question",
    "new topic",
    "now analyze",
    "analyze my last",
    "sync my",
    "what should i study",
    "what openings have i",
)

_STUDY_PHRASES = (
    "what should i study",
    "my weaknesses",
    "how am i doing",
    "study plan",
    "areas of improvement",
    "areas to improve",
    "what to work on",
)

_OPENING_STATS_PHRASES = (
    "opening stats",
    "opening statistics",
    "my openings",
    "repertoire stats",
    "win rate",
    "opening performance",
    "how did i do",
)

_FULL_LIBRARY_PHRASES = (
    "all synced",
    "all my games",
    "all games",
    "full library",
    "every game",
    "500 games",
    "synced games",
)

_TABLE_PHRASES = (
    "table",
    "breakdown",
    "by variation",
    "split",
)

_DETAIL_CONTINUATION_PHRASES = (
    "no,",
    "give me a table",
    "show a table",
    "all games",
    "white and black",
    "as white",
    "as black",
    "more detail",
    "based on all",
)

_BOARD_PHRASES = (
    "here",
    "this position",
    "on the board",
    "this line",
    "what should i play",
    "the plan",
    "pawn structure",
)


def intake_enabled() -> bool:
    raw = os.environ.get("PROMPT_INTAKE_ENABLED", "true").strip().lower()
    return raw not in ("0", "false", "no", "off")


def intake_model() -> str:
    return os.environ.get("INTAKE_MODEL", DEFAULT_INTAKE_MODEL).strip() or DEFAULT_INTAKE_MODEL


def _truncate(text: str, limit: int = MAX_MESSAGE_CHARS) -> str:
    text = text.strip()
    if len(text) <= limit:
        return text
    return text[: limit - 1] + "…"


def thread_user_text(payload: dict[str, Any]) -> str:
    """Concatenate prior user messages for constraint inheritance on continuations."""
    parts: list[str] = []
    for m in payload.get("thread") or []:
        if m.get("role") == "user":
            content = str(m.get("content") or "").strip()
            if content:
                parts.append(content)
    return "\n".join(parts)


def split_latest_user_turn(
    messages: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], dict[str, Any] | None]:
    if not messages:
        return [], None
    if messages[-1].get("role") == "user":
        return list(messages[:-1]), messages[-1]
    return list(messages), None


def build_intake_payload(
    messages: list[dict[str, Any]],
    *,
    raw_messages: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Prior chat as role+content only; latest user message may include board_context."""
    source = raw_messages if raw_messages is not None else messages
    prior, latest = split_latest_user_turn(source)
    max_turns = int(os.environ.get("INTAKE_MAX_THREAD_MESSAGES", str(MAX_THREAD_MESSAGES)))
    prior = prior[-max_turns:] if max_turns > 0 else []

    thread: list[dict[str, str]] = []
    for m in prior:
        role = m.get("role")
        if role not in ("user", "assistant"):
            continue
        thread.append(
            {
                "role": str(role),
                "content": _truncate(str(m.get("content") or "")),
            }
        )

    latest_block: dict[str, Any] = {"content": ""}
    if latest is not None:
        latest_block["content"] = _truncate(str(latest.get("content") or ""))
        bc = latest.get("board_context")
        if isinstance(bc, dict) and bc.get("fen"):
            latest_block["board_context"] = {
                "fen": str(bc.get("fen") or "")[:200],
                "moves_san": [str(x) for x in (bc.get("moves_san") or [])[:80]],
                "label": str(bc.get("label") or "")[:120] or None,
            }

    return {
        "thread": thread,
        "latest_user_message": latest_block,
        "thread_length": len(thread),
    }


def build_heuristic_intake(
    *,
    latest_text: str,
    thread_text: str = "",
    thread_length: int = 0,
    has_board_context: bool = False,
) -> dict[str, Any]:
    """Rule-based intake when the LLM router is unavailable."""
    from chessapp.agent.query_constraints import (
        detect_game_limit,
        extract_query_constraints,
        is_continuation_refine,
        looks_like_library_stats,
    )

    text = latest_text.lower()
    constraints = extract_query_constraints(
        latest_text, thread_text=thread_text if thread_length > 0 else ""
    )

    has_stats = looks_like_library_stats(latest_text) or (
        thread_length > 0 and looks_like_library_stats(thread_text)
    )
    has_study = any(p in text for p in _STUDY_PHRASES)
    explicit_study = any(
        p in text for p in ("study plan", "what should i study", "weakness", "what to work on")
    )

    intent = "general_coach"
    if any(p in text for p in _LIVE_SYNC_PHRASES):
        intent = "game_review"
    elif has_stats and (detect_game_limit(latest_text) or "summary" in text or not explicit_study):
        intent = "recent_games_summary"
    elif has_study or any(p in text for p in _OPENING_STATS_PHRASES):
        intent = "study_planning"
    elif has_stats:
        intent = "recent_games_summary"

    thread_relation = "new_request" if thread_length == 0 else "continuation"
    if any(p in text for p in _NEW_REQUEST_PHRASES):
        thread_relation = "new_request"
    elif thread_length > 0 and (
        any(p in text for p in _CONTINUATION_PHRASES) or is_continuation_refine(latest_text)
    ):
        thread_relation = "continuation"

    position_scope = "off_board"
    if has_board_context and any(p in text for p in _BOARD_PHRASES):
        position_scope = "board_position"

    tools: list[str] = []
    if intent == "game_review":
        tools = ["trainer_fetch_latest_game"]
    elif intent in ("study_planning", "recent_games_summary"):
        tools = ["trainer_query_player_data"]

    return {
        "thread_relation": thread_relation,
        "continuation_confidence": 0.7,
        "confidence": 0.65,
        "primary_intent": intent,
        "position_scope": position_scope,
        "game_data_scope": "live_sync" if intent == "game_review" else "cache_only",
        "game_reference": "latest_live" if intent == "game_review" else "cached_library",
        "needs_clarification": False,
        "clarifying_question": None,
        "normalized_user_text": None,
        "routing_notes": "heuristic_intake",
        "preferred_first_tools": tools,
        "reply_style": "review_report" if constraints.get("wants_table") else "detailed",
        "ignore_prior_context": thread_relation == "new_request",
        "active_topic": {"kind": intent, "summary": latest_text[:120]},
        "carry_forward": {
            "topic_summary": latest_text[:200] if thread_relation == "continuation" else None,
            "phase_focus": None,
            "opening_name": constraints.get("opening"),
            "entities_mentioned": [],
        },
        "query_constraints": constraints,
        "intake_source": "heuristic",
    }


def refine_intake(
    intake: dict[str, Any],
    *,
    latest_text: str,
    has_board_context: bool,
    thread_length: int,
    thread_text: str = "",
) -> dict[str, Any]:
    """Deterministic overrides on top of model intake."""
    from chessapp.agent.query_constraints import (
        extract_query_constraints,
        is_continuation_refine,
        looks_like_library_stats,
    )

    text = latest_text.lower()

    if thread_length == 0:
        intake["thread_relation"] = "new_request"
        intake["ignore_prior_context"] = True

    if any(p in text for p in _LIVE_SYNC_PHRASES):
        intake["game_data_scope"] = "live_sync"
        intake["game_reference"] = "latest_live"
        if intake.get("primary_intent") == "general_coach":
            intake["primary_intent"] = "game_review"
        if "trainer_fetch_latest_game" not in intake.get("preferred_first_tools", []):
            intake["preferred_first_tools"] = ["trainer_fetch_latest_game"] + list(
                intake.get("preferred_first_tools") or []
            )[:2]

    elif any(p in text for p in _CACHE_GAME_PHRASES) and intake.get("game_data_scope") == "not_applicable":
        intake["game_data_scope"] = "cache_only"
        if intake.get("game_reference") == "none":
            intake["game_reference"] = "cached_library"

    if has_board_context and any(p in text for p in _BOARD_PHRASES):
        if not any(p in text for p in _LIVE_SYNC_PHRASES):
            intake["position_scope"] = "board_position"
            intake["game_data_scope"] = "not_applicable"
            intake["game_reference"] = "none"

    explicit_new = any(p in text for p in _NEW_REQUEST_PHRASES)
    explicit_cont = thread_length > 0 and any(p in text for p in _CONTINUATION_PHRASES)
    short = len(text.split()) <= 8

    if explicit_new and not explicit_cont:
        intake["thread_relation"] = "new_request"
        intake["ignore_prior_context"] = True
    elif explicit_cont and (short or "what about" in text or "how about" in text):
        intake["thread_relation"] = "continuation"
        intake["ignore_prior_context"] = False
    elif explicit_new:
        intake["thread_relation"] = "new_request"
        intake["ignore_prior_context"] = True

    if intake.get("thread_relation") == "continuation" and intake.get("game_data_scope") == "live_sync":
        if not any(p in text for p in _LIVE_SYNC_PHRASES):
            intake["game_data_scope"] = "cache_only"
            intake["game_reference"] = "descriptive"

    # Library stats vs study plan — stats/summary wins unless explicit study/weakness language
    has_study = any(p in text for p in _STUDY_PHRASES)
    has_stats = looks_like_library_stats(latest_text) or (
        thread_length > 0 and looks_like_library_stats(thread_text)
    )

    if has_stats and not has_study:
        if intake.get("primary_intent") in ("general_coach", "study_planning"):
            intake["primary_intent"] = "recent_games_summary"
    elif has_study:
        if intake.get("primary_intent") in ("general_coach", "recent_games_summary"):
            intake["primary_intent"] = "study_planning"

    if any(p in text for p in _OPENING_STATS_PHRASES):
        intake["primary_intent"] = "study_planning"
        intake["prefetch_scope"] = "by_color"
    elif has_stats:
        intake["prefetch_scope"] = intake.get("prefetch_scope") or "by_color"

    if any(p in text for p in _FULL_LIBRARY_PHRASES):
        intake["prefetch_scope"] = "full_library"
        if intake.get("primary_intent") == "general_coach":
            intake["primary_intent"] = "recent_games_summary"

    if any(p in text for p in _TABLE_PHRASES):
        intake["reply_style"] = "review_report"
        intake["prefetch_scope"] = intake.get("prefetch_scope") or "by_color"

    if thread_length > 0 and (
        any(p in text for p in _DETAIL_CONTINUATION_PHRASES) or is_continuation_refine(latest_text)
    ):
        intake["prefetch_recipe"] = "continuation_more_detail"
        intake["reply_style"] = "review_report"
        intake["prefetch_scope"] = intake.get("prefetch_scope") or "by_color"
        if intake.get("primary_intent") == "general_coach" and (
            has_stats or looks_like_library_stats(thread_text)
        ):
            intake["primary_intent"] = "recent_games_summary"
        intake["thread_relation"] = "continuation"
        intake["ignore_prior_context"] = False
        if "trainer_query_player_data" not in (intake.get("preferred_first_tools") or []):
            intake["preferred_first_tools"] = ["trainer_query_player_data"] + list(
                intake.get("preferred_first_tools") or []
            )[:2]

    constraints = extract_query_constraints(
        latest_text,
        intake=intake,
        thread_text=thread_text if thread_length > 0 else "",
    )
    intake["query_constraints"] = constraints

    intent = str(intake.get("primary_intent") or "")
    if intent in ("study_planning", "recent_games_summary") and intake.get("position_scope") != "board_position":
        preferred = list(intake.get("preferred_first_tools") or [])
        if "trainer_query_player_data" not in preferred:
            intake["preferred_first_tools"] = ["trainer_query_player_data"] + preferred[:2]

    tools = intake.get("preferred_first_tools")
    if isinstance(tools, list):
        intake["preferred_first_tools"] = tools[:3]

    return intake


def format_intake_for_coach(intake: dict[str, Any]) -> str:
    compact = {
        k: intake[k]
        for k in (
            "thread_relation",
            "continuation_confidence",
            "confidence",
            "primary_intent",
            "position_scope",
            "game_data_scope",
            "game_reference",
            "ignore_prior_context",
            "active_topic",
            "carry_forward",
            "query_constraints",
            "prefetch_query_spec",
            "preferred_first_tools",
            "reply_style",
            "routing_notes",
        )
        if k in intake
    }
    lines = [
        "## Prompt intake (routing — authoritative for this turn)",
        "Derived from prior chat text and the latest user message only (no prior tool/board metadata).",
        "Follow this plan for tool choice and scope. Do not mention intake to the user.",
        "",
        json.dumps(compact, indent=2, ensure_ascii=False),
    ]
    if intake.get("thread_relation") == "continuation":
        lines.append(
            "Continue the same subject as active_topic unless the user clearly changed task."
        )
    if intake.get("thread_relation") == "new_request":
        lines.append("Treat as a new task; do not assume entities from earlier turns.")
    if intake.get("position_scope") == "board_position":
        lines.append(
            "User is about the coach board position — use board_context and pre-computed "
            "position advice; do not sync games unless asked."
        )
    if intake.get("game_data_scope") == "live_sync":
        lines.append(
            "User wants a live platform pull — prefer trainer_fetch_latest_game or "
            "trainer_sync_and_fetch_games, not cache-only listing."
        )
    elif intake.get("game_data_scope") == "cache_only":
        lines.append("Use cached/imported games — do not re-sync unless the user asks.")
    tools = intake.get("preferred_first_tools") or []
    if tools:
        lines.append(f"Call these tools first when needed: {', '.join(tools)}.")
    if intake.get("prefetch_query_spec"):
        lines.append("Library query was pre-fetched — use coach_brief from tool results.")
    return "\n".join(lines)


def should_return_clarification(intake: dict[str, Any]) -> bool:
    if not intake.get("needs_clarification"):
        return False
    question = intake.get("clarifying_question")
    if not isinstance(question, str) or not question.strip():
        return False
    conf = float(intake.get("confidence") or 0)
    return conf < 0.85


def apply_normalized_user_message(
    messages: list[dict[str, Any]],
    intake: dict[str, Any],
) -> list[dict[str, Any]]:
    normalized = intake.get("normalized_user_text")
    if not isinstance(normalized, str) or not normalized.strip():
        return messages
    if not messages or messages[-1].get("role") != "user":
        return messages
    out = list(messages[:-1])
    last = dict(messages[-1])
    last["content"] = normalized.strip()
    out.append(last)
    return out


@dataclass
class IntakeRunResult:
    """Intake output plus diagnostics for logging and analysis."""

    intake: dict[str, Any] | None
    payload: dict[str, Any] | None = None
    raw_intake: dict[str, Any] | None = None
    error: str | None = None
    skipped_reason: str | None = None


async def run_prompt_intake(
    messages: list[dict[str, Any]],
    *,
    raw_messages: list[dict[str, Any]] | None = None,
) -> IntakeRunResult:
    if not intake_enabled():
        return IntakeRunResult(intake=None, skipped_reason="intake_disabled")

    payload = build_intake_payload(messages, raw_messages=raw_messages)
    latest = payload.get("latest_user_message") or {}
    latest_text = str(latest.get("content") or "")
    has_board = bool(isinstance(latest.get("board_context"), dict) and latest.get("board_context"))
    thread_length = int(payload.get("thread_length") or 0)
    thread_text = thread_user_text(payload)

    if not latest_text.strip():
        return IntakeRunResult(intake=None, skipped_reason="empty_user_message")

    def _heuristic_result(reason: str, *, error: str | None = None) -> IntakeRunResult:
        return IntakeRunResult(
            intake=build_heuristic_intake(
                latest_text=latest_text,
                thread_text=thread_text,
                thread_length=thread_length,
                has_board_context=has_board,
            ),
            payload=payload,
            skipped_reason=reason,
            error=error,
        )

    key = os.environ.get("OPENAI_API_KEY", "").strip()
    if not key:
        return _heuristic_result("heuristic_no_api_key")

    from openai import AsyncOpenAI

    client = AsyncOpenAI(api_key=key)
    raw_intake: dict[str, Any] | None = None
    try:
        response = await client.chat.completions.create(
            model=intake_model(),
            temperature=0,
            messages=[
                {"role": "system", "content": INTAKE_SYSTEM_PROMPT},
                {"role": "user", "content": json.dumps(payload, ensure_ascii=False)},
            ],
            response_format={
                "type": "json_schema",
                "json_schema": {
                    "name": "prompt_intake",
                    "strict": True,
                    "schema": INTAKE_JSON_SCHEMA,
                },
            },
        )
        raw = response.choices[0].message.content or "{}"
        parsed = json.loads(raw)
        if not isinstance(parsed, dict):
            return _heuristic_result("heuristic_bad_llm_response", error="intake_response_not_object")
        raw_intake = parsed
    except Exception as e:
        return _heuristic_result("heuristic_llm_error", error=str(e))

    refined = refine_intake(
        raw_intake,
        latest_text=latest_text,
        has_board_context=has_board,
        thread_length=thread_length,
        thread_text=thread_text,
    )
    refined["intake_source"] = "llm"
    return IntakeRunResult(
        intake=refined,
        payload=payload,
        raw_intake=raw_intake,
    )
