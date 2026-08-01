"""Build per-game intelligence snapshots from analysis payloads."""

from __future__ import annotations

import asyncio
import json
from collections import Counter
from typing import Any

from chessapp.games.models import ImportedGame
from chessapp.insights.snapshot_structures import collect_structures_reached
from chessapp.insights.opening_identity import resolve_opening_identity
from chessapp.insights.opening_hierarchy import normalize_opening_name, path_without_redundant_short

SNAPSHOT_VERSION = 2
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
        pop = float(match.get("popularity") or match.get("white") or 0) + float(
            match.get("black") or 0
        )
        if _classify_move_popularity(pop) in ("sideline", "unknown"):
            return ply
    return None


def _canonical_opening(
    name: str,
    eco: str,
    *,
    pgn_name: str | None = None,
    positions: list[dict] | None = None,
    hierarchy_path: list[str] | None = None,
    catalog_uci: str | None = None,
) -> dict:
    canon = resolve_opening_identity(
        name=name,
        eco=eco,
        pgn_name=pgn_name,
        positions=positions,
        catalog_uci=catalog_uci,
    )
    if hierarchy_path and canon.get("resolved") and not canon.get("catalog_uci"):
        path = path_without_redundant_short(hierarchy_path)
        if path:
            canon = {**canon, "path": path, "depth": len(path)}
    return canon


def _phase_mistakes(positions: list[dict], phases_insight: dict | None) -> dict[str, dict[str, int]]:
    from chessapp.analysis.services.game_insights.phases import phase_at_ply

    phases_dict = phases_insight if isinstance(phases_insight, dict) else {}
    out: dict[str, dict[str, int]] = {
        "opening": {},
        "middlegame": {},
        "endgame": {},
    }
    for p in positions:
        tag = p.get("tag_type")
        if tag not in ("blunder", "mistake", "inaccuracy"):
            continue
        ply = int(p.get("ply_number") or 0)
        phase = str(p.get("phase") or "").strip().lower()
        if not phase and phases_dict:
            phase = phase_at_ply(phases_dict, ply)
        if phase not in out:
            phase = "middlegame"
        bucket = out[phase]
        bucket[str(tag)] = int(bucket.get(str(tag)) or 0) + 1
    return out


def _resolve_phases_dict(
    positions: list[dict],
    phases_insight: dict | None,
) -> dict[str, Any]:
    from chessapp.analysis.services.game_insights.phases import compute_phases

    if phases_insight and phases_insight.get("opening_end_move") is not None:
        phases_dict = dict(phases_insight)
        if phases_dict.get("opening_end_ply") is None and positions:
            computed = compute_phases(positions)
            phases_dict["opening_end_ply"] = computed.get("opening_end_ply")
        if phases_dict.get("middlegame_start_move") is None:
            opening_end = int(phases_dict.get("opening_end_move") or 1)
            phases_dict.setdefault("middlegame_start_move", opening_end + 1)
        phases_dict.setdefault("segments", phases_dict.get("segments") or [])
        return phases_dict
    if positions:
        return compute_phases(positions)
    return {
        "opening_end_move": 1,
        "opening_end_ply": 0,
        "middlegame_start_move": 2,
        "endgame_start_move": None,
        "segments": [],
    }


def _phases_block(phases_dict: dict[str, Any]) -> dict[str, Any]:
    return {
        "opening_end_move": phases_dict.get("opening_end_move"),
        "opening_end_ply": phases_dict.get("opening_end_ply"),
        "middlegame_start_move": phases_dict.get("middlegame_start_move"),
        "endgame_start_move": phases_dict.get("endgame_start_move"),
        "segments": phases_dict.get("segments") or [],
    }


def _phase_evals_block(
    positions: list[dict],
    phases_dict: dict[str, Any],
    *,
    user_color: str,
    phases_insight: dict | None = None,
) -> dict[str, Any]:
    from chessapp.analysis.services.game_insights.phases import (
        opening_standing_from_eval,
        phase_boundary_evals,
    )

    boundary = phase_boundary_evals(positions, phases_dict)
    opening_end_cp = boundary.get("opening_end_cp_white")
    if opening_end_cp is None and phases_insight:
        opening_end_cp = phases_insight.get("opening_end_eval_cp")

    color = user_color if user_color in ("white", "black") else None
    return {
        "opening_end_cp_white": opening_end_cp,
        "middlegame_start_cp_white": boundary.get("middlegame_start_cp_white"),
        "endgame_start_cp_white": boundary.get("endgame_start_cp_white"),
        "opening_standing": opening_standing_from_eval(opening_end_cp, color),
    }


def _enrich_snapshot_v2(
    snap: dict[str, Any],
    *,
    positions: list[dict],
    phases_insight: dict | None,
    user_color: str,
) -> dict[str, Any]:
    from chessapp.analysis.services.game_insights.accuracy import (
        compute_accuracy,
        compute_accuracy_by_phase,
    )

    phases_dict = _resolve_phases_dict(positions, phases_insight)
    canon = snap.get("canonical_opening") or {}

    snap["snapshot_version"] = SNAPSHOT_VERSION
    snap["catalog_uci"] = canon.get("catalog_uci")
    snap["phases"] = _phases_block(phases_dict)
    snap["phase_evals"] = _phase_evals_block(
        positions,
        phases_dict,
        user_color=user_color,
        phases_insight=phases_insight,
    )
    if snap.get("accuracy") is None and positions:
        snap["accuracy"] = compute_accuracy(positions)
    snap["accuracy_by_phase"] = compute_accuracy_by_phase(positions, phases_dict)
    return snap


def extract_opening_family(snap: dict[str, Any]) -> str:
    path = snap.get("opening_hierarchy") or []
    if path:
        return str(path[0])[:128]
    canon = snap.get("canonical_opening") or {}
    family = canon.get("family")
    if family:
        return str(family)[:128]
    name = str(snap.get("classified_opening") or "").strip()
    if ":" in name:
        return name.split(":", 1)[0].strip()[:128]
    if name:
        return name[:128]
    return "__unresolved__"


def extract_user_accuracy(snap: dict[str, Any]) -> float | None:
    acc = snap.get("accuracy")
    if not isinstance(acc, dict):
        return None
    user_color = str(snap.get("user_color") or "")
    val = acc.get(user_color) if user_color in ("white", "black") else acc.get("overall")
    if val is None:
        return None
    try:
        return float(val)
    except (TypeError, ValueError):
        return None


def extract_index_fields(snap: dict[str, Any], game: ImportedGame) -> dict[str, Any]:
    """Denormalized columns for SQL filters on game_insight_snapshots."""
    phase_evals = snap.get("phase_evals") or {}
    canon = snap.get("canonical_opening") or {}
    return {
        "snapshot_version": int(snap.get("snapshot_version") or SNAPSHOT_VERSION),
        "catalog_uci": (snap.get("catalog_uci") or canon.get("catalog_uci") or "")[:512] or None,
        "opening_family": extract_opening_family(snap),
        "eco": (snap.get("eco") or canon.get("eco") or "")[:8] or None,
        "user_color": str(snap.get("user_color") or "unknown")[:8],
        "opening_standing": phase_evals.get("opening_standing"),
        "user_accuracy": extract_user_accuracy(snap),
        "played_at": game.played_at,
        "time_class": (game.time_class or "")[:32] or None,
        "source": (game.source or snap.get("source") or "")[:32] or None,
    }


def _deepest_opening_label(positions: list[dict]) -> tuple[str, str]:
    best_name, best_eco, best_ply = "", "", -1
    for p in positions:
        ply = int(p.get("ply_number") or 0)
        if ply > BOOK_EXIT_MAX_PLY:
            break
        name, eco = _opening_name_from_data(p.get("opening_data"))
        if name:
            name = normalize_opening_name(name)
        if name and ply >= best_ply:
            best_name, best_eco, best_ply = name, eco, ply
    return best_name, best_eco


def _snapshot_from_insights(
    game: ImportedGame,
    detail: dict[str, Any],
    insights: dict[str, Any],
    *,
    user_color: str = "unknown",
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
                    "ply": ply,
                    "move": (ply + 1) // 2 if ply > 0 else None,
                    "tag": tag,
                    "san": p.get("move_san") or p.get("move_uci") or "?",
                    "cp_loss": p.get("cp_loss"),
                }
            )
    critical_plies.sort(key=lambda x: (x.get("cp_loss") or 0), reverse=True)

    book_exit_ply = opening.get("book_exit_ply")
    if book_exit_ply is None:
        book_exit_ply = _detect_book_exit_ply(positions)

    classified_name = (opening.get("name") or game.opening_name or "").strip()
    classified_eco = opening.get("eco") or ""
    hierarchy_path = opening.get("hierarchy_path") or []
    phases_insight = insights.get("phases")
    if hasattr(phases_insight, "model_dump"):
        phases_insight = phases_insight.model_dump()

    canon = _canonical_opening(
        classified_name,
        classified_eco,
        pgn_name=game.opening_name,
        positions=positions,
        hierarchy_path=hierarchy_path or None,
        catalog_uci=opening.get("catalog_uci"),
    )

    snap = {
        "imported_game_id": game.id,
        "source": game.source,
        "user_color": user_color,
        "canonical_opening": canon,
        "opening_hierarchy": canon.get("path") or [],
        "classified_opening": canon.get("name") or classified_name,
        "eco": canon.get("eco") or classified_eco,
        "book_exit_move": opening.get("book_exit_move")
        or ((int(book_exit_ply) + 1) // 2 if book_exit_ply is not None else None),
        "book_exit_ply": book_exit_ply,
        "book_exit_class": opening.get("book_exit_class"),
        "mistake_counts": {
            "blunder": int(mistakes.get("blunders") or mistakes.get("blunder") or 0),
            "mistake": int(mistakes.get("mistakes") or mistakes.get("mistake") or 0),
            "inaccuracy": int(mistakes.get("inaccuracies") or mistakes.get("inaccuracy") or 0),
        },
        "top_motifs": [
            {"motif": m.get("motif"), "count": m.get("count")}
            for m in (insights.get("tactical_motifs") or {}).get("top_motifs") or []
        ],
        "critical_plies": critical_plies[:8],
        "structures_reached": collect_structures_reached(
            positions,
            book_exit_ply=int(book_exit_ply) if book_exit_ply is not None else None,
            critical_plies=critical_plies,
        ),
        "phase_mistakes": _phase_mistakes(positions, phases_insight),
        "total_moves": max(0, len(positions) - 1),
        "accuracy": insights.get("accuracy"),
        "result": game.result,
        "played_at": game.played_at.isoformat() if game.played_at else None,
    }
    return _enrich_snapshot_v2(
        snap,
        positions=positions,
        phases_insight=phases_insight if isinstance(phases_insight, dict) else None,
        user_color=user_color,
    )


def build_snapshot(
    game: ImportedGame,
    detail: dict,
    *,
    user_color: str = "unknown",
) -> dict[str, Any]:
    insights = detail.get("insights")
    if insights:
        return _snapshot_from_insights(game, detail, insights, user_color=user_color)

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
            critical_plies.append(
                {
                    "ply": ply,
                    "move": (ply + 1) // 2 if ply > 0 else None,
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
    canon = _canonical_opening(
        classified_name,
        classified_eco,
        pgn_name=game.opening_name or detail.get("opening_name"),
        positions=positions,
    )

    book_exit_ply = _detect_book_exit_ply(positions)
    book_exit_class = None
    if book_exit_ply is not None:
        od = next(
            (p.get("opening_data") for p in positions if p.get("ply_number") == book_exit_ply),
            None,
        )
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

    snap = {
        "imported_game_id": game.id,
        "source": game.source,
        "user_color": user_color,
        "canonical_opening": canon,
        "opening_hierarchy": canon.get("path") or [],
        "classified_opening": canon.get("name") or classified_name,
        "eco": classified_eco,
        "book_exit_move": (book_exit_ply + 1) // 2 if book_exit_ply else None,
        "book_exit_ply": book_exit_ply,
        "book_exit_class": book_exit_class,
        "mistake_counts": dict(mistake_counts),
        "top_motifs": [{"motif": m, "count": c} for m, c in motif_counts.most_common(5)],
        "critical_plies": critical_plies[:8],
        "structures_reached": collect_structures_reached(
            positions,
            book_exit_ply=book_exit_ply,
            critical_plies=critical_plies,
        ),
        "phase_mistakes": _phase_mistakes(positions, None),
        "total_moves": max(0, len(positions) - 1),
        "result": game.result,
        "played_at": game.played_at.isoformat() if game.played_at else None,
    }
    return _enrich_snapshot_v2(
        snap,
        positions=positions,
        phases_insight=None,
        user_color=user_color,
    )


def snapshot_to_json(snapshot: dict[str, Any]) -> str:
    return json.dumps(snapshot, separators=(",", ":"))


def snapshot_from_json(raw: str | None) -> dict | None:
    if not raw:
        return None
    try:
        v = json.loads(raw)
        return v if isinstance(v, dict) else None
    except json.JSONDecodeError:
        return None


def refresh_snapshot_for_game(session, game: ImportedGame) -> None:
    """Re-fetch analysis detail and rebuild snapshot (insights layer, not Stockfish)."""
    from chessapp.games.services.game_analysis import refresh_intelligence_snapshot

    asyncio.run(refresh_intelligence_snapshot(session, game))
