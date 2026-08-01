"""Aggregate per-game snapshots into a deterministic player report (up to N games)."""

from __future__ import annotations

from collections import Counter, defaultdict
from datetime import datetime, timezone
from statistics import mean, median
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from chessapp.analysis.enrichment.chess_structure.theory import spec_for_id
from chessapp.games.models import ImportedGame
from chessapp.insights.intelligence_report import _build_study_queue
from chessapp.insights.opening_identity import ensure_canonical_opening, opening_tree_keys
from chessapp.insights.opening_hierarchy import parse_opening_hierarchy
from chessapp.insights.snapshot_service import load_snapshot

REPORT_VERSION = 1


def _result_bucket(result: str, user_color: str) -> str | None:
    r = (result or "").strip()
    if r in ("1-0", "0-1", "1/2-1/2", "*"):
        if user_color == "white":
            if r == "1-0":
                return "win"
            if r == "0-1":
                return "loss"
            if r == "1/2-1/2":
                return "draw"
        elif user_color == "black":
            if r == "0-1":
                return "win"
            if r == "1-0":
                return "loss"
            if r == "1/2-1/2":
                return "draw"
    return None


def _opening_label(snap: dict, game: ImportedGame) -> str:
    canon = ensure_canonical_opening(snap, game)
    return (canon.get("name") or "Unknown").strip() or "Unknown"


def _opening_eco(snap: dict) -> str:
    canon = snap.get("canonical_opening") or {}
    return (canon.get("eco") or snap.get("eco") or "").strip()


def _opening_path_labels(snap: dict, game: ImportedGame) -> list[str]:
    canon = ensure_canonical_opening(snap, game)
    path = canon.get("path") or []
    if path:
        return list(path)
    from chessapp.insights.opening_hierarchy import parse_opening_hierarchy

    label = _opening_label(snap, game)
    return parse_opening_hierarchy(label) if label != "Unknown" else []


def _color_accuracy(snap: dict, user_color: str) -> float | None:
    acc = snap.get("accuracy")
    if not isinstance(acc, dict):
        return None
    key = user_color if user_color in ("white", "black") else "overall"
    val = acc.get(key)
    if val is None:
        val = acc.get("overall")
    try:
        return float(val) if val is not None else None
    except (TypeError, ValueError):
        return None


def _score_pct(results: Counter) -> float | None:
    wins = int(results.get("win") or 0)
    draws = int(results.get("draw") or 0)
    losses = int(results.get("loss") or 0)
    decided = wins + draws + losses
    if not decided:
        return None
    return round(100.0 * (wins + 0.5 * draws) / decided, 1)


def _structure_display_name(structure_id: str) -> str:
    spec = spec_for_id(structure_id)
    return spec.name if spec else structure_id.replace("_", " ").title()


def build_player_report(
    db: Session,
    client_id: str,
    *,
    limit: int = 100,
    games: list[ImportedGame] | None = None,
    scope_label: str | None = None,
) -> dict[str, Any]:
    """
    Cross-game aggregates from stored snapshots — coach cites this instead of reading PGNs.

    When `games` is provided, aggregates only that list (same window as a player-data query).
    """
    cid = client_id.strip()
    limit = max(1, min(int(limit), 500))

    if games is None:
        games = list(
            db.execute(
                select(ImportedGame)
                .where(
                    ImportedGame.client_id == cid,
                    ImportedGame.analysis_complete.is_(True),
                )
                .order_by(ImportedGame.played_at.desc().nullslast(), ImportedGame.created_at.desc())
                .limit(limit)
            )
            .scalars()
            .all()
        )

    snapshots: list[tuple[ImportedGame, dict]] = []
    for g in games:
        snap = load_snapshot(db, g)
        if snap:
            snapshots.append((g, snap))

    games_with_analysis = len(games)
    games_with_snapshot = len(snapshots)
    pending_snapshot = games_with_analysis - games_with_snapshot

    color_counts: Counter[str] = Counter()
    mistake_totals: Counter[str] = Counter()
    phase_mistakes: dict[str, Counter[str]] = {
        "opening": Counter(),
        "middlegame": Counter(),
        "endgame": Counter(),
    }
    motif_totals: Counter[str] = Counter()
    opening_stats: dict[str, dict[str, Any]] = {}
    hierarchy_game_ids: dict[str, set[int]] = defaultdict(set)
    structure_game_ids: dict[str, set[int]] = defaultdict(set)
    structure_hits: Counter[str] = Counter()
    structure_results: dict[str, Counter[str]] = defaultdict(Counter)
    structure_accuracy: dict[str, list[float]] = defaultdict(list)
    book_exit_moves: list[int] = []
    early_book_exits = 0

    for game, snap in snapshots:
        uc = str(snap.get("user_color") or "unknown")
        color_counts[uc] += 1

        mc = snap.get("mistake_counts") or {}
        for tag in ("blunder", "mistake", "inaccuracy"):
            mistake_totals[tag] += int(mc.get(tag) or 0)

        for phase, tags in (snap.get("phase_mistakes") or {}).items():
            if phase not in phase_mistakes:
                continue
            if isinstance(tags, dict):
                for tag, n in tags.items():
                    phase_mistakes[phase][str(tag)] += int(n or 0)

        for m in snap.get("top_motifs") or []:
            motif_totals[str(m.get("motif"))] += int(m.get("count") or 0)

        bucket = _result_bucket(game.result, uc)
        accuracy = _color_accuracy(snap, uc)

        label = _opening_label(snap, game)
        eco = _opening_eco(snap)
        key = f"{label}|{eco}" if eco else label
        if key not in opening_stats:
            opening_stats[key] = {
                "name": label,
                "eco": eco,
                "count": 0,
                "results": Counter(),
            }
        opening_stats[key]["count"] += 1
        if bucket:
            opening_stats[key]["results"][bucket] += 1

        for hlabel in _opening_path_labels(snap, game):
            hierarchy_game_ids[hlabel].add(game.id)

        seen_structs: set[str] = set()
        for entry in snap.get("structures_reached") or []:
            sid = str(entry.get("structure_id") or "")
            if not sid:
                continue
            structure_hits[sid] += 1
            structure_game_ids[sid].add(game.id)
            if sid in seen_structs:
                continue
            seen_structs.add(sid)
            if bucket:
                structure_results[sid][bucket] += 1
            if accuracy is not None:
                structure_accuracy[sid].append(accuracy)

        bem = snap.get("book_exit_move")
        if bem is None:
            bep = snap.get("book_exit_ply")
            bem = (int(bep) + 1) // 2 if bep else None
        if bem is not None:
            book_exit_moves.append(int(bem))
            if int(bem) <= 8:
                early_book_exits += 1

    n = games_with_snapshot
    insights: list[str] = []
    if n == 0:
        insights.append(
            "No analyzed games with intelligence snapshots yet. Sync games, run analysis, "
            "then POST /api/insights/players/me/rebuild-snapshots."
        )
    else:
        if motif_totals:
            top_motif, top_count = motif_totals.most_common(1)[0]
            insights.append(f"Most common missed motif: {top_motif} ({top_count}×).")
        if opening_stats:
            top = max(opening_stats.values(), key=lambda x: x["count"])
            insights.append(f"Most played line: {top['name']} ({top['count']} games).")
        if structure_game_ids:
            top_sid = max(structure_game_ids.keys(), key=lambda s: len(structure_game_ids[s]))
            disp = _structure_display_name(top_sid)
            insights.append(
                f"Pawn structure '{disp}' reached in {len(structure_game_ids[top_sid])} of {n} games."
            )
        if motif_totals and len(motif_totals) >= 2:
            second = motif_totals.most_common(2)[1]
            insights.append(f"Also frequently missed: {second[0]} ({second[1]}×).")
        if early_book_exits >= 2:
            insights.append(
                f"Left master book by move 8 in {early_book_exits} of {n} games."
            )
        if book_exit_moves:
            insights.append(f"Median book-exit move: {int(median(book_exit_moves))}.")

    top_openings = sorted(
        opening_stats.values(),
        key=lambda x: (-int(x["count"]), x["name"]),
    )[:10]
    for row in top_openings:
        row["results"] = dict(row["results"])

    sorted_hierarchy_labels = sorted(
        hierarchy_game_ids.keys(),
        key=lambda s: (-len(hierarchy_game_ids[s]), s),
    )
    openings_hierarchy = [
        {
            "label": label,
            "games": len(hierarchy_game_ids[label]),
            "level": len(parse_opening_hierarchy(label)) - 1 if label else 0,
        }
        for label in sorted_hierarchy_labels
    ][:20]

    structures_habits = []
    for sid in sorted(
        structure_game_ids.keys(),
        key=lambda s: (-len(structure_game_ids[s]), s),
    )[:12]:
        results = structure_results[sid]
        record = {
            "win": int(results.get("win") or 0),
            "draw": int(results.get("draw") or 0),
            "loss": int(results.get("loss") or 0),
        }
        acc_vals = structure_accuracy[sid]
        structures_habits.append(
            {
                "structure_id": sid,
                "name": _structure_display_name(sid),
                "games": len(structure_game_ids[sid]),
                "sample_hits": structure_hits[sid],
                "record": record,
                "score_pct": _score_pct(results),
                "avg_accuracy": round(mean(acc_vals), 1) if acc_vals else None,
            }
        )

    study_queue = _build_study_queue(snapshots)

    full_report = {
        "report_version": REPORT_VERSION,
        "generated_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "limit": limit,
        "scope_label": scope_label,
        "games_analyzed": games_with_analysis,
        "games_with_snapshot": games_with_snapshot,
        "pending_snapshot": pending_snapshot,
        "user_color_distribution": dict(color_counts),
        "mistake_totals": {
            "blunder": mistake_totals["blunder"],
            "mistake": mistake_totals["mistake"],
            "inaccuracy": mistake_totals["inaccuracy"],
        },
        "phase_mistakes": {ph: dict(c) for ph, c in phase_mistakes.items()},
        "top_motifs": [{"motif": m, "count": c} for m, c in motif_totals.most_common(8)],
        "top_openings": top_openings,
        "openings_hierarchy": openings_hierarchy,
        "structures_habits": structures_habits,
        "early_book_exit_games": early_book_exits,
        "median_book_exit_move": int(median(book_exit_moves)) if book_exit_moves else None,
        "insights": insights,
        "study_queue": study_queue,
    }
    from chessapp.insights.coach_library_brief import build_coach_player_report

    full_report["coach_brief"] = build_coach_player_report(full_report)
    return full_report
