"""Coach chat turn — delegates to agent tool loop (no sys.path hacks)."""

from __future__ import annotations

import os
from typing import Any

from chessapp.shared.config import settings as _settings


def _ensure_agent_env() -> None:
    base = _settings().chessapp_api_url.rstrip("/")
    os.environ.setdefault("OPENING_TRAINER_API_URL", base)
    os.environ.setdefault("CHESSAPP_API_URL", base)


async def coach_chat_turn(
    messages: list[dict[str, Any]],
    *,
    client_id: str,
    raw_messages: list[dict[str, Any]] | None = None,
    session_id: str | None = None,
) -> dict[str, Any]:
    _ensure_agent_env()
    from chessapp.agent.chat import run_chat_turn

    return await run_chat_turn(
        messages,
        client_id=client_id,
        raw_messages=raw_messages,
        session_id=session_id,
    )
