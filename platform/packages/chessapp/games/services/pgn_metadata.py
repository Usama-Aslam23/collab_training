from __future__ import annotations

import io
import re
from datetime import datetime, timezone

import chess.pgn

_ECO_URL_RE = re.compile(r'\[ECOUrl\s+"([^"]+)"\]', re.IGNORECASE)


def eco_url_to_opening_name(url: str | None) -> str | None:
    """
    Convert a Chess.com ECOUrl slug into a human-readable opening name.

    Example:
      English-Opening-Symmetrical-Fianchetto-Rubinstein-Variation
      → English Opening: Symmetrical, Fianchetto, Rubinstein Variation
    """
    if not url or "chess.com/openings/" not in url.lower():
        return None
    slug = url.split("/openings/")[-1].split("...")[0].strip("-")
    if not slug:
        return None
    words = slug.replace("-", " ").split()
    if not words:
        return None
    try:
        opening_idx = next(i for i, w in enumerate(words) if w.lower() == "opening")
    except StopIteration:
        try:
            defense_idx = next(i for i, w in enumerate(words) if w.lower() == "defense")
        except StopIteration:
            return " ".join(words)
        family = " ".join(words[: defense_idx + 1])
        rest = words[defense_idx + 1 :]
    else:
        family = " ".join(words[: opening_idx + 1])
        rest = words[opening_idx + 1 :]

    if rest and rest[-1].lower() == "variation":
        rest = rest[:-1]
    if not rest:
        return family
    if len(rest) == 1:
        return f"{family}: {rest[0]} Variation"
    subs = ", ".join(rest)
    return f"{family}: {subs} Variation"


def opening_name_from_pgn_headers(headers: chess.pgn.Headers) -> str | None:
    return _opening_name_from_headers(headers)


def _opening_name_from_headers(headers: chess.pgn.Headers) -> str | None:
    opening = (headers.get("Opening") or "").strip()
    if opening:
        return opening[:255]
    eco_url = (headers.get("ECOUrl") or "").strip()
    if eco_url:
        parsed = eco_url_to_opening_name(eco_url)
        if parsed:
            return parsed[:255]
    match = _ECO_URL_RE.search(str(headers))
    if match:
        parsed = eco_url_to_opening_name(match.group(1))
        if parsed:
            return parsed[:255]
    return None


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
    opening = _opening_name_from_headers(h)
    return {
        "white_player": (h.get("White") or "?").strip()[:255],
        "black_player": (h.get("Black") or "?").strip()[:255],
        "result": (h.get("Result") or "*").strip()[:20],
        "opening_name": opening,
        "played_at": played_at,
    }
