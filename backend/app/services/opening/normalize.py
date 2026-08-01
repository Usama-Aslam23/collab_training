"""Map raw provider payloads to OpeningInfo (decoupled from Lichess field names)."""

from __future__ import annotations

import logging
from typing import Any

import chess

from app.schemas.opening import OpeningInfo, OpeningMoveInfo, OpeningNameInfo

logger = logging.getLogger(__name__)

# Minimum share of the top continuation to consider the position "book-like"
_IS_BOOK_MIN_POPULARITY = 0.015


def normalize_lichess_masters_or_lichess(
    raw: dict[str, Any],
    *,
    board: chess.Board,
) -> OpeningInfo:
    """
    Normalize Lichess `/masters` or `/lichess` JSON.

    Expects top-level keys: white, draws, black, moves (list), opening (optional dict).
    Each move: uci, san, white, draws, black, opening (optional).
    """
    try:
        pos_w = int(raw.get("white") or 0)
        pos_d = int(raw.get("draws") or 0)
        pos_b = int(raw.get("black") or 0)
        pos_total = pos_w + pos_d + pos_b
        side = board.turn  # True = white to move

        o_raw = raw.get("opening")
        opening = OpeningNameInfo(
            name=str(o_raw.get("name", "") or "") if isinstance(o_raw, dict) else "",
            eco=str(o_raw.get("eco", "") or "") if isinstance(o_raw, dict) else "",
        )

        moves_raw = raw.get("moves") or []
        if not isinstance(moves_raw, list):
            moves_raw = []

        moves_out: list[OpeningMoveInfo] = []
        for m in moves_raw:
            if not isinstance(m, dict):
                continue
            uci = str(m.get("uci", "") or "")
            san = str(m.get("san", "") or "")
            mw = int(m.get("white") or 0)
            md = int(m.get("draws") or 0)
            mb = int(m.get("black") or 0)
            mtot = mw + md + mb
            if mtot <= 0:
                continue

            if pos_total > 0:
                popularity = mtot / pos_total
            else:
                popularity = 0.0

            if side:  # white to move — white is the mover
                winrate = (mw + 0.5 * md) / mtot
            else:
                winrate = (mb + 0.5 * md) / mtot

            moves_out.append(
                OpeningMoveInfo(
                    uci=uci,
                    san=san,
                    popularity=round(min(1.0, max(0.0, popularity)), 6),
                    winrate=round(min(1.0, max(0.0, winrate)), 6),
                )
            )

        moves_out.sort(key=lambda x: x.popularity, reverse=True)

        max_pop = moves_out[0].popularity if moves_out else 0.0
        is_book = bool(
            (opening.name and pos_total >= 50)
            or max_pop >= _IS_BOOK_MIN_POPULARITY
        )

        return OpeningInfo(opening=opening, moves=moves_out, is_book=is_book)
    except Exception as e:
        logger.warning("normalize_lichess failed: %s", e)
        return OpeningInfo()


def empty_opening() -> OpeningInfo:
    return OpeningInfo()
