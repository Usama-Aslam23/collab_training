"""Persist and load ChessGrammar tactical themes per game position."""

from __future__ import annotations

import json
import logging
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from chessapp.analysis.core.config import settings
from chessapp.analysis.models.game_position_theme import GamePositionTheme
from chessapp.analysis.services.chessgrammar_queue import enqueue_theme_task, queue_enabled
from chessapp.analysis.services.game_theme_integration import (
    DEFAULT_MAX_THEMED_MOVES,
    _is_important_move,
    load_themes_for_fen,
)

logger = logging.getLogger(__name__)


def chessgrammar_config_key() -> str:
    patterns = settings.chessgrammar_patterns()
    pattern_part = ",".join(sorted(patterns)) if patterns else "*"
    return (
        f"v1|{settings.CHESSGRAMMAR_DEPTH}|{pattern_part}|"
        f"{int(settings.CHESSGRAMMAR_WITH_SEQUENCE)}|{settings.CHESSGRAMMAR_MIN_CONFIDENCE}"
    )


def load_cached_themes_for_positions(
    session: Session,
    game_position_ids: list[int],
    *,
    config_key: str | None = None,
) -> dict[int, list[dict[str, Any]]]:
    if not game_position_ids:
        return {}
    key = config_key or chessgrammar_config_key()
    rows = session.execute(
        select(GamePositionTheme).where(
            GamePositionTheme.game_position_id.in_(game_position_ids),
            GamePositionTheme.config_key == key,
        )
    ).scalars().all()
    out: dict[int, list[dict[str, Any]]] = {}
    for row in rows:
        try:
            data = json.loads(row.themes_json)
            out[row.game_position_id] = data if isinstance(data, list) else []
        except json.JSONDecodeError:
            logger.warning("invalid themes_json for game_position_id=%s", row.game_position_id)
            out[row.game_position_id] = []
    return out


def upsert_position_themes(
    session: Session,
    game_position_id: int,
    themes: list[dict[str, Any]],
    *,
    config_key: str | None = None,
) -> None:
    key = config_key or chessgrammar_config_key()
    payload = json.dumps(themes)
    row = session.get(GamePositionTheme, game_position_id)
    if row is None:
        session.add(
            GamePositionTheme(
                game_position_id=game_position_id,
                themes_json=payload,
                config_key=key,
            )
        )
    else:
        row.themes_json = payload
        row.config_key = key
    session.flush()


def attach_themes_to_positions(
    session: Session,
    positions: list[dict[str, Any]],
    *,
    fetch_missing: bool = False,
    max_themed_moves: int = DEFAULT_MAX_THEMED_MOVES,
) -> list[dict[str, Any]]:
    """
    Attach tactical themes to position dicts.

    - fetch_missing=False (GET): load from DB only; never call ChessGrammar.
    - fetch_missing=True (process_game): enqueue ChessGrammar work for important moves without cache.
    """
    for p in positions:
        p.setdefault("themes", [])

    if max_themed_moves <= 0 or len(positions) < 2:
        return positions

    config_key = chessgrammar_config_key()
    gp_ids = [int(p["game_position_id"]) for p in positions[1:] if p.get("game_position_id")]
    cached = load_cached_themes_for_positions(session, gp_ids, config_key=config_key)

    fen_cache: dict[str, list[dict[str, Any]]] = {}
    themed_count = 0

    for i in range(1, len(positions)):
        if themed_count >= max_themed_moves:
            break

        current = positions[i]
        prev = positions[i - 1]
        gp_id = current.get("game_position_id")
        if gp_id is None:
            continue

        if not _is_important_move(
            tag_type=current.get("tag_type"),
            cp_loss=current.get("cp_loss"),
            eval_before=prev.get("eval_cp"),
            eval_after=current.get("eval_cp"),
        ):
            continue

        gp_id_int = int(gp_id)
        cached_themes = cached.get(gp_id_int)
        if cached_themes:
            current["themes"] = cached_themes
            themed_count += 1
            continue

        if not fetch_missing:
            continue

        fen_before = prev.get("fen")
        if not fen_before:
            continue

        # Queue the call rather than blocking game processing on ChessGrammar rate limits.
        if queue_enabled():
            enqueue_theme_task(session, game_position_id=gp_id_int, fen=str(fen_before), force=True)
            current["themes"] = []
            cached[gp_id_int] = []
            continue

        # Fallback: legacy inline call (when queue disabled)
        if fen_before in fen_cache:
            themes = fen_cache[fen_before]
        else:
            themes = load_themes_for_fen(fen_before)
            fen_cache[fen_before] = themes

        current["themes"] = themes
        upsert_position_themes(session, gp_id_int, themes, config_key=config_key)
        cached[gp_id_int] = themes
        if themes:
            themed_count += 1

    return positions
