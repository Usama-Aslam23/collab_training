"""Bridge to chessapp_mcp OpenAI chat (MCP tool implementations)."""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Any

from ..config import chessapp_api_base_url, chessapp_user_id, openai_api_key  # noqa: F401 — loads .env

_MCP_ROOT = Path(__file__).resolve().parents[4] / "mcp"
if _MCP_ROOT.is_dir() and str(_MCP_ROOT) not in sys.path:
    sys.path.insert(0, str(_MCP_ROOT))

# MCP tools call trainer/analyzer HTTP APIs (same defaults as cursor-mcp.json).
os.environ.setdefault("OPENING_TRAINER_API_URL", "http://127.0.0.1:8000")
os.environ.setdefault("CHESSAPP_API_URL", chessapp_api_base_url())
os.environ.setdefault("CHESSAPP_USER_ID", str(chessapp_user_id()))


def _load_chat():
    from chessapp_mcp.chat import run_chat_turn  # noqa: PLC0415

    return run_chat_turn


async def coach_chat_turn(
    messages: list[dict[str, Any]],
    *,
    client_id: str,
    raw_messages: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    run_chat_turn = _load_chat()
    return await run_chat_turn(
        messages,
        client_id=client_id,
        raw_messages=raw_messages,
    )
