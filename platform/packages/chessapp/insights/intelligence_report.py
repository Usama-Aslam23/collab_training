"""Aggregate per-game snapshots into player intelligence report + study queue."""

from __future__ import annotations

from collections import Counter
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from chessapp.games.models import ImportedGame
from .snapshot_service import load_snapshot


def build_intelligence_report(
    db: Session,
    client_id: str,
    *,
    limit: int = 20,
) -> dict:
    cid = client_id.strip()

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

    total_blunders = 0
    total_mistakes = 0
    total_inaccuracies = 0
    motif_totals: Counter[str] = Counter()
    opening_counts: Counter[str] = Counter()
    early_book_exits = 0

    for game, snap in snapshots:
        mc = snap.get("mistake_counts") or {}
        total_blunders += int(mc.get("blunder") or 0)
        total_mistakes += int(mc.get("mistake") or 0)
        total_inaccuracies += int(mc.get("inaccuracy") or 0)
        for m in snap.get("top_motifs") or []:
            motif_totals[str(m.get("motif"))] += int(m.get("count") or 0)
        canon = snap.get("canonical_opening") or {}
        label = (
            canon.get("name") or snap.get("classified_opening") or game.opening_name or "Unknown"
        ).strip()
        if label:
            opening_counts[label] += 1
        bem = snap.get("book_exit_move")
        if bem is None:
            bep = snap.get("book_exit_ply")
            bem = (int(bep) + 1) // 2 if bep else None
        if bem is not None and int(bem) <= 8:
            early_book_exits += 1

    insights: list[str] = []
    n = games_with_snapshot
    if n == 0:
        insights.append("No analyzed games with intelligence data yet. Sync games and run batch analysis.")
    else:
        if total_blunders or total_mistakes:
            insights.append(
                f"Across {n} games: {total_blunders} blunder(s), {total_mistakes} mistake(s), "
                f"{total_inaccuracies} inaccuracy(ies)."
            )
        if motif_totals:
            top_motif, top_count = motif_totals.most_common(1)[0]
            insights.append(f"Most common missed motif: {top_motif} ({top_count}×).")
        if opening_counts:
            top_opening, open_n = opening_counts.most_common(1)[0]
            insights.append(f"Most played opening: {top_opening} ({open_n} games).")
        if early_book_exits >= 2:
            insights.append(
                f"You left master book early (by move 8) in {early_book_exits} of {n} games."
            )

    study_queue = _build_study_queue(snapshots)

    return {
        "generated_at": datetime.utcnow().isoformat() + "Z",
        "games_analyzed": games_with_analysis,
        "games_with_snapshot": games_with_snapshot,
        "pending_snapshot": pending_snapshot,
        "mistake_totals": {
            "blunder": total_blunders,
            "mistake": total_mistakes,
            "inaccuracy": total_inaccuracies,
        },
        "top_motifs": [
            {"motif": m, "count": c} for m, c in motif_totals.most_common(5)
        ],
        "top_openings": [
            {"name": name, "count": c} for name, c in opening_counts.most_common(5)
        ],
        "early_book_exit_games": early_book_exits,
        "insights": insights,
        "study_queue": study_queue,
    }


def _normalize_critical_entry(c: object) -> dict | None:
    """Support legacy dict entries and older snapshots that stored ply ints only."""
    if isinstance(c, dict):
        return c
    if isinstance(c, int):
        ply = c
        return {
            "ply": ply,
            "move": (ply + 1) // 2 if ply > 0 else None,
            "tag": "mistake",
            "san": "?",
            "cp_loss": 0,
        }
    return None


def _build_study_queue(snapshots: list[tuple[ImportedGame, dict]]) -> list[dict]:
    items: list[dict] = []
    seen: set[str] = set()

    ranked_critical: list[tuple[int, ImportedGame, dict]] = []
    for game, snap in snapshots:
        for raw in snap.get("critical_plies") or []:
            c = _normalize_critical_entry(raw)
            if c is None:
                continue
            cp = int(c.get("cp_loss") or 0)
            ranked_critical.append((cp, game, c))
    ranked_critical.sort(key=lambda x: x[0], reverse=True)

    for cp, game, c in ranked_critical[:5]:
        move = c.get("move")
        if move is None:
            ply = int(c.get("ply") or 0)
            move = (ply + 1) // 2 if ply > 0 else None
        if move is None:
            continue
        key = f"crit-{game.id}-{move}"
        if key in seen:
            continue
        seen.add(key)
        items.append(
            {
                "id": key,
                "kind": "critical_moment",
                "priority": len(items) + 1,
                "title": f"Review {c.get('tag')} on move {move} — {c.get('san')}",
                "subtitle": _game_subtitle(game),
                "href": f"/games/{game.id}?move={move}",
                "action_label": "Review game",
            }
        )

    for game, snap in snapshots:
        if len(items) >= 8:
            break
        bem = snap.get("book_exit_move")
        if bem is None:
            bep = snap.get("book_exit_ply")
            bem = (int(bep) + 1) // 2 if bep else None
        if bem is None:
            continue
        key = f"gap-{game.id}"
        if key in seen:
            continue
        seen.add(key)
        opening = snap.get("classified_opening") or game.opening_name or "your repertoire"
        items.append(
            {
                "id": key,
                "kind": "repertoire_gap",
                "priority": len(items) + 1,
                "title": f"Check gaps — {opening}",
                "subtitle": f"Book exit around move {bem} · {_game_subtitle(game)}",
                "href": f"/gaps?game={game.id}",
                "action_label": "Find gaps",
            }
        )

    for game, snap in snapshots:
        if len(items) >= 10:
            break
        if int((snap.get("mistake_counts") or {}).get("blunder") or 0) < 2:
            continue
        key = f"reanalyze-{game.id}"
        if key in seen:
            continue
        seen.add(key)
        items.append(
            {
                "id": key,
                "kind": "deep_review",
                "priority": len(items) + 1,
                "title": "Multiple blunders in one game",
                "subtitle": _game_subtitle(game),
                "href": f"/games/{game.id}",
                "action_label": "Review full game",
            }
        )

    return items[:10]


def _game_subtitle(game: ImportedGame) -> str:
    parts = [f"{game.white_player} vs {game.black_player}", game.result]
    if game.time_class:
        parts.append(game.time_class)
    if game.played_at:
        parts.append(game.played_at.strftime("%Y-%m-%d"))
    return " · ".join(parts)
