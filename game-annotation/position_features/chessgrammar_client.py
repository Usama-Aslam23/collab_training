"""
ChessGrammar client (copied/adapted for independent game-annotation package).

Docs: https://chessgrammar.com/docs/api-reference
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from typing import Any

CHESSGRAMMAR_PATTERNS = (
    "fork",
    "pin",
    "skewer",
    "discovered_attack",
    "double_check",
    "back_rank_mate",
    "smothered_mate",
    "deflection",
    "interference",
    "trapped_piece",
)

DEFAULT_BASE_URL = "https://chessgrammar.com/api/v1"


class ChessGrammarError(RuntimeError):
    pass


def resolve_chessgrammar_config(
    *,
    base_url: str | None = None,
    api_key: str | None = None,
) -> tuple[str, str | None]:
    """Resolve URL/key from args or environment (CHESSGRAMMAR_*)."""
    url = (base_url or os.environ.get("CHESSGRAMMAR_BASE_URL") or DEFAULT_BASE_URL).strip()
    key = api_key if api_key is not None else os.environ.get("CHESSGRAMMAR_API_KEY")
    if key is not None:
        key = key.strip() or None
    return url, key


def _headers(api_key: str | None) -> dict[str, str]:
    headers = {"Content-Type": "application/json"}
    if api_key and api_key.strip():
        headers["Authorization"] = f"Bearer {api_key.strip()}"
    return headers


def _post_json(
    *,
    base_url: str,
    path: str,
    payload: dict[str, Any],
    api_key: str | None,
    timeout_s: float,
) -> dict[str, Any]:
    url = base_url.rstrip("/") + path
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers=_headers(api_key),
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout_s) as resp:
            body = resp.read().decode("utf-8")
    except urllib.error.HTTPError as e:
        try:
            msg = e.read().decode("utf-8")
        except Exception:
            msg = str(e)
        raise ChessGrammarError(f"ChessGrammar HTTP {e.code}: {msg}") from e
    except urllib.error.URLError as e:
        raise ChessGrammarError(f"ChessGrammar connection error: {e}") from e

    try:
        data = json.loads(body)
    except json.JSONDecodeError as e:
        raise ChessGrammarError(f"ChessGrammar invalid JSON: {body[:200]}") from e
    if not isinstance(data, dict):
        raise ChessGrammarError("ChessGrammar response must be a JSON object")
    return data


def _parse_tactics_list(data: dict[str, Any]) -> list[dict[str, Any]]:
    tactics = data.get("tactics")
    if not isinstance(tactics, list):
        return []
    return [t for t in tactics if isinstance(t, dict)]


def extract_tactics_from_fen(
    *,
    fen: str,
    base_url: str | None = None,
    patterns: list[str] | None = None,
    depth: str = "l2",
    with_sequence: bool = False,
    api_key: str | None = None,
    timeout_s: float = 25.0,
) -> list[dict[str, Any]]:
    """POST /extract — analyze a single position."""
    url, key = resolve_chessgrammar_config(base_url=base_url, api_key=api_key)
    payload: dict[str, Any] = {
        "fen": fen,
        "depth": depth,
        "with_sequence": with_sequence,
    }
    if patterns:
        payload["patterns"] = patterns
    data = _post_json(
        base_url=url,
        path="/extract",
        payload=payload,
        api_key=key,
        timeout_s=timeout_s,
    )
    return _parse_tactics_list(data)
