"""Build per-game intelligence snapshots from chessapp analysis payloads."""

from __future__ import annotations

import json
from collections import Counter
from typing import Any

from ..models import ImportedGame

BOOK_EXIT_MAX_PLY = 24
MAINLINE_POP = 0.05
COMMON_POP = 0.01


def _opening_name_from_data(data: dict | None) -> tuple[str, str]:
    if not data:
        return "", ""
    opening = data.get("opening") or {}
    if isinstance(opening, dict):
        return str(opening.get("name") or ""), str(opening.get("eco") or "")
    return "", ""


def _classify_move_popularity(pop: float) -> str:
    if pop >= MAINLINE_POP:
        return "mainline"
    if pop >= COMMON_POP:
        return "common"
    if pop > 0:
        return "sideline"
    return "unknown"


def _detect_book_exit_ply(positions: list[dict]) -> int | None:
    """First user-move ply where played move is rare/unknown in master book (opening phase)."""
    for p in positions:
        ply = int(p.get("ply_number") or 0)
        if ply <= 0 or ply > BOOK_EXIT_MAX_PLY:
            continue
        od = p.get("opening_data")
        if not od:
            continue
        played_uci = (p.get("move_uci") or "").strip()
        if not played_uci:
            continue
        moves = od.get("moves") or []
        match = next((m for m in moves if m.get("uci") == played_uci), None)
        if match is None:
            return ply
        pop = float(match.get("popularity") or 0)
        if pop < COMMON_POP:
            return ply
        if not od.get("is_book") and not od.get("isBook"):
            return ply
    return None


def _deepest_opening_label(positions: list[dict]) -> tuple[str, str]:
    best_name, best_eco, best_ply = "", "", -1
    for p in positions:
        ply = int(p.get("ply_number") or 0)
        if ply > BOOK_EXIT_MAX_PLY:
            break
        name, eco = _opening_name_from_data(p.get("opening_data"))
        if name and ply >= best_ply:
            best_name, best_eco, best_ply = name, eco, ply
    return best_name, best_eco


def build_snapshot(imported: ImportedGame, detail: dict[str, Any]) -> dict[str, Any]:
    insights = detail.get("insights")
    if insights:
        return _snapshot_from_insights(imported, detail, insights)


    positions = detail.get("positions") or []
    mistake_counts: Counter[str] = Counter()
    motif_counts: Counter[str] = Counter()
    critical_plies: list[dict[str, Any]] = []

    for p in positions:
        ply = int(p.get("ply_number") or 0)
        if ply <= 0:
            continue
        tag = p.get("tag_type")
        if tag in ("blunder", "mistake", "inaccuracy"):
            mistake_counts[str(tag)] += 1
        if tag in ("blunder", "mistake"):
            move = (ply + 1) // 2 if ply > 0 else None
            critical_plies.append(
                {
                    "move": move,
                    "tag": tag,
                    "san": p.get("move_san") or p.get("move_uci") or "?",
                    "cp_loss": p.get("cp_loss"),
                }
            )
        for t in p.get("themes") or []:
            if isinstance(t, dict) and t.get("motif"):
                motif_counts[str(t["motif"])] += 1

    critical_plies.sort(key=lambda x: (x.get("cp_loss") or 0), reverse=True)

    classified_name, classified_eco = _deepest_opening_label(positions)
    if not classified_name:
        classified_name = (imported.opening_name or detail.get("opening_name") or "").strip()

    book_exit_ply = _detect_book_exit_ply(positions)
    book_exit_class = None
    if book_exit_ply is not None:
        od = next((p.get("opening_data") for p in positions if p.get("ply_number") == book_exit_ply), None)
        played_uci = next(
            (p.get("move_uci") for p in positions if p.get("ply_number") == book_exit_ply),
            "",
        )
        moves = (od or {}).get("moves") or []
        match = next((m for m in moves if m.get("uci") == played_uci), None)
        if match:
            book_exit_class = _classify_move_popularity(float(match.get("popularity") or 0))
        else:
            book_exit_class = "unknown"

    return {
        "classified_opening": classified_name,
        "eco": classified_eco,
        "book_exit_move": (book_exit_ply + 1) // 2 if book_exit_ply else None,
        "book_exit_class": book_exit_class,
        "mistake_counts": dict(mistake_counts),
        "top_motifs": [{"motif": m, "count": c} for m, c in motif_counts.most_common(5)],
        "critical_plies": critical_plies[:8],
        "total_moves": max(0, len(positions) - 1),
    }


def snapshot_from_json(raw: str | None) -> dict[str, Any] | None:
    if not raw:
        return None
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return None


def snapshot_to_json(data: dict[str, Any]) -> str:
    return json.dumps(data, separators=(",", ":"))


def _snapshot_from_insights(
    imported: ImportedGame,
    detail: dict[str, Any],
    insights: dict[str, Any],
) -> dict[str, Any]:
    opening = insights.get("opening") or {}
    mistakes = insights.get("mistakes") or {}
    positions = detail.get("positions") or []
    critical_plies: list[dict[str, Any]] = []
    for p in positions:
        tag = p.get("tag_type")
        if tag in ("blunder", "mistake"):
            ply = int(p.get("ply_number") or 0)
            critical_plies.append(
                {
                    "move": (ply + 1) // 2 if ply > 0 else None,
                    "tag": tag,
                    "san": p.get("move_san") or p.get("move_uci") or "?",
                    "cp_loss": p.get("cp_loss"),
                }
            )
    critical_plies.sort(key=lambda x: (x.get("cp_loss") or 0), reverse=True)
    return {
        "classified_opening": opening.get("name") or imported.opening_name or "",
        "eco": opening.get("eco") or "",
        "book_exit_move": opening.get("book_exit_move") or opening.get("book_exit_ply"),
        "book_exit_class": opening.get("book_exit_class"),
        "mistake_counts": {
            "blunder": int(mistakes.get("blunders") or 0),
            "mistake": int(mistakes.get("mistakes") or 0),
            "inaccuracy": int(mistakes.get("inaccuracies") or 0),
        },
        "top_motifs": [
            {"motif": m.get("motif"), "count": m.get("count")}
            for m in (insights.get("tactical_motifs") or {}).get("top_motifs") or []
        ],
        "critical_plies": critical_plies[:8],
        "total_moves": max(0, len(positions) - 1),
        "accuracy": insights.get("accuracy"),
    }
