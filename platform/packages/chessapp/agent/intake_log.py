"""Append-only JSONL logs: user prompt and intake-enriched prompt only."""

from __future__ import annotations

import json
import logging
import os
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

_DEFAULT_LOG_DIR = Path(__file__).resolve().parents[3] / "logs" / "prompt-intake"


def intake_log_enabled() -> bool:
    raw = os.environ.get("PROMPT_INTAKE_LOG_ENABLED", "true").strip().lower()
    return raw not in ("0", "false", "no", "off")


def intake_log_dir() -> Path:
    custom = os.environ.get("PROMPT_INTAKE_LOG_DIR", "").strip()
    if custom:
        return Path(custom).expanduser()
    return _DEFAULT_LOG_DIR


def _log_file_for_today() -> Path:
    day = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    return intake_log_dir() / f"prompt-intake-{day}.jsonl"


def write_intake_log(record: dict[str, Any]) -> str | None:
    """Append one JSON object as a line. Returns log file path or None if disabled/failed."""
    if not intake_log_enabled():
        return None
    try:
        path = _log_file_for_today()
        path.parent.mkdir(parents=True, exist_ok=True)
        line = json.dumps(record, ensure_ascii=False, default=str)
        with path.open("a", encoding="utf-8") as f:
            f.write(line + "\n")
        logger.debug("prompt log: %s", path)
        return str(path)
    except Exception as e:
        logger.warning("prompt log write failed: %s", e)
        return None


def new_turn_id() -> str:
    return str(uuid.uuid4())


def build_enriched_prompt(
    user_prompt: str,
    intake: dict[str, Any] | None,
    *,
    skipped_reason: str | None = None,
    error: str | None = None,
) -> str:
    """
    Text the coach turn is steered with after intake: normalized user line plus routing context.
    """
    base = user_prompt.strip()
    if intake:
        normalized = intake.get("normalized_user_text")
        if isinstance(normalized, str) and normalized.strip():
            base = normalized.strip()

    if not intake:
        if skipped_reason:
            return f"{base}\n\n[intake skipped: {skipped_reason}]"
        if error:
            return f"{base}\n\n[intake error: {error}]"
        return base

    lines = [base, "", "---", "Routing:"]
    for key in (
        "thread_relation",
        "primary_intent",
        "position_scope",
        "game_data_scope",
        "game_reference",
    ):
        val = intake.get(key)
        if val:
            lines.append(f"- {key}: {val}")
    active = intake.get("active_topic") or {}
    if isinstance(active, dict) and active.get("summary"):
        lines.append(f"- topic: {active['summary']}")
    carry = intake.get("carry_forward") or {}
    if isinstance(carry, dict) and carry.get("topic_summary"):
        lines.append(f"- carry_forward: {carry['topic_summary']}")
    notes = intake.get("routing_notes")
    if isinstance(notes, str) and notes.strip():
        lines.append(f"- notes: {notes.strip()}")
    tools = intake.get("preferred_first_tools")
    if isinstance(tools, list) and tools:
        lines.append(f"- first_tools: {', '.join(str(t) for t in tools)}")
    return "\n".join(lines)


def build_prompt_pair_log_record(
    *,
    turn_id: str,
    client_id: str,
    session_id: str | None,
    user_prompt: str,
    enriched_prompt: str,
) -> dict[str, Any]:
    return {
        "ts": datetime.now(timezone.utc).isoformat(),
        "turn_id": turn_id,
        "client_id": client_id,
        "session_id": session_id,
        "user_prompt": user_prompt,
        "enriched_prompt": enriched_prompt,
    }


def log_user_and_enriched_prompt(
    *,
    turn_id: str,
    client_id: str,
    session_id: str | None,
    user_prompt: str,
    intake: dict[str, Any] | None,
    skipped_reason: str | None = None,
    error: str | None = None,
) -> str | None:
    enriched = build_enriched_prompt(
        user_prompt,
        intake,
        skipped_reason=skipped_reason,
        error=error,
    )
    return write_intake_log(
        build_prompt_pair_log_record(
            turn_id=turn_id,
            client_id=client_id,
            session_id=session_id,
            user_prompt=user_prompt.strip(),
            enriched_prompt=enriched,
        )
    )
