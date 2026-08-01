from __future__ import annotations

import io
from datetime import datetime, timezone

import chess.pgn


def metadata_from_pgn(raw_pgn: str) -> dict[str, str | datetime | None]:
    game = chess.pgn.read_game(io.StringIO(raw_pgn.strip()))
    if game is None:
        raise ValueError("No game in PGN")
    h = game.headers
    played_at = None
    date = h.get("Date")
    if date and "?" not in date:
        try:
            played_at = datetime.strptime(date.strip()[:10], "%Y.%m.%d").replace(tzinfo=timezone.utc)
        except ValueError:
            pass
    opening = (h.get("Opening") or "").strip() or None
    return {
        "white_player": (h.get("White") or "?").strip()[:255],
        "black_player": (h.get("Black") or "?").strip()[:255],
        "result": (h.get("Result") or "*").strip()[:20],
        "opening_name": opening[:255] if opening else None,
        "played_at": played_at,
    }
