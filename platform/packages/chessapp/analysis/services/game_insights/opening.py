"""Opening variation detection from Lichess opening explorer enrichment."""

from __future__ import annotations

from typing import Any

from chessapp.analysis.core.config import settings
from chessapp.analysis.services.game_insights.move_numbers import ply_to_move_number
from chessapp.insights.opening_identity import resolve_opening_identity
from chessapp.insights.opening_hierarchy import normalize_opening_name


def _as_opening_dict(data: Any) -> dict | None:
    if data is None:
        return None
    if isinstance(data, dict):
        return data
    if hasattr(data, "model_dump"):
        return data.model_dump(by_alias=True)
    return None

BOOK_EXIT_MAX_PLY = settings.OPENING_MAX_PLY_NUMBER
MAINLINE_POP = 0.05
COMMON_POP = 0.01


def _opening_from_data(data: dict | None) -> tuple[str, str]:
    if not data:
        return "", ""
    opening = data.get("opening") or {}
    if isinstance(opening, dict):
        return str(opening.get("name") or ""), str(opening.get("eco") or "")
    return "", ""


def _classify_popularity(pop: float) -> str:
    if pop >= MAINLINE_POP:
        return "mainline"
    if pop >= COMMON_POP:
        return "common"
    if pop > 0:
        return "sideline"
    return "unknown"


def detect_book_exit(positions: list[dict[str, Any]]) -> tuple[int | None, str | None, str | None]:
    for p in positions:
        ply = int(p.get("ply_number") or 0)
        if ply <= 0 or ply > BOOK_EXIT_MAX_PLY:
            continue
        od = _as_opening_dict(p.get("opening_data"))
        if not od:
            continue
        played_uci = (p.get("move_uci") or "").strip()
        if not played_uci:
            continue
        moves = od.get("moves") or []
        match = next(
            (m for m in moves if (m.get("uci") if isinstance(m, dict) else getattr(m, "uci", None)) == played_uci),
            None,
        )
        if match is None:
            san = p.get("move_san") or played_uci
            return ply, san, "unknown"
        pop = float(
            match.get("popularity") if isinstance(match, dict) else getattr(match, "popularity", 0) or 0
        )
        if pop < COMMON_POP:
            san = p.get("move_san") or played_uci
            return ply, san, _classify_popularity(pop)
    return None, None, None


def build_opening_variation(
    positions: list[dict[str, Any]],
    *,
    pgn_opening_name: str | None,
) -> dict[str, Any]:
    line_san: list[str] = []
    best_name, best_eco, best_ply = "", "", -1

    for p in positions:
        ply = int(p.get("ply_number") or 0)
        if ply <= 0 or ply > BOOK_EXIT_MAX_PLY:
            continue
        san = (p.get("move_san") or "").strip()
        if san:
            line_san.append(san)
        name, eco = _opening_from_data(_as_opening_dict(p.get("opening_data")))
        if name:
            name = normalize_opening_name(name)
        if name and ply >= best_ply:
            best_name, best_eco, best_ply = name, eco, ply

    if not best_name and pgn_opening_name:
        best_name = normalize_opening_name(pgn_opening_name)
    else:
        best_name = normalize_opening_name(best_name)

    book_exit_ply, book_exit_san, book_exit_class = detect_book_exit(positions)

    resolved = resolve_opening_identity(
        name=best_name,
        eco=best_eco,
        pgn_name=pgn_opening_name,
        positions=positions,
    )

    return {
        "name": resolved.get("name") or best_name,
        "eco": resolved.get("eco") or best_eco,
        "hierarchy_path": resolved.get("path") or [],
        "catalog_uci": resolved.get("catalog_uci"),
        "book_exit_move": ply_to_move_number(book_exit_ply) if book_exit_ply else None,
        "book_exit_san": book_exit_san,
        "book_exit_class": book_exit_class,
        "variation_line_san": line_san,
    }
