"""
Client for ChessGrammar tactical motif extraction API.

Docs: https://chessgrammar.com/docs/api-reference
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Any

# Official v1 pattern filter values (POST /extract, POST /extract_game)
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


class ChessGrammarError(RuntimeError):
    pass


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
    base_url: str,
    fen: str,
    patterns: list[str] | None = None,
    depth: str = "l2",
    with_sequence: bool = False,
    api_key: str | None = None,
    timeout_s: float = 25.0,
) -> list[dict[str, Any]]:
    """POST /extract — analyze a single position."""
    payload: dict[str, Any] = {
        "fen": fen,
        "depth": depth,
        "with_sequence": with_sequence,
    }
    if patterns:
        payload["patterns"] = patterns
    data = _post_json(
        base_url=base_url,
        path="/extract",
        payload=payload,
        api_key=api_key,
        timeout_s=timeout_s,
    )
    return _parse_tactics_list(data)


def extract_tactics_from_pgn(
    *,
    base_url: str,
    pgn: str,
    mode: str = "played",
    patterns: list[str] | None = None,
    depth: str = "l2",
    with_sequence: bool = False,
    api_key: str | None = None,
    timeout_s: float = 180.0,
) -> list[dict[str, Any]]:
    """POST /extract_game — analyze all positions in a PGN."""
    payload: dict[str, Any] = {
        "pgn": pgn,
        "mode": mode,
        "depth": depth,
        "with_sequence": with_sequence,
    }
    if patterns:
        payload["patterns"] = patterns
    data = _post_json(
        base_url=base_url,
        path="/extract_game",
        payload=payload,
        api_key=api_key,
        timeout_s=timeout_s,
    )
    return _parse_tactics_list(data)


def health_check(*, base_url: str, api_key: str | None = None, timeout_s: float = 10.0) -> dict[str, Any]:
    """GET /health"""
    url = base_url.rstrip("/") + "/health"
    req = urllib.request.Request(url, headers=_headers(api_key), method="GET")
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
    return json.loads(body)
