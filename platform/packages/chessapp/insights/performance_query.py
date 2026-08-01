"""Filterable cross-game performance query — strengths/weaknesses, not raw rows.

Aggregates stored intelligence snapshots into win/draw/loss, score %, accuracy, and
mistake rates, broken down by opening / variation / structure / color / format / phase.
The coach cites this instead of dumping per-game data.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from chessapp.games.models import ImportedGame
from chessapp.insights.player_report import (
    _opening_label,
    _opening_path_labels,
    _result_bucket,
)
from chessapp.insights.snapshot_service import load_snapshot

QUERY_VERSION = 1
DEFAULT_MIN_GAMES = 3


def _parse_date(value: str | None) -> datetime | None:
    if not value:
        return None
    text = value.strip()
    for fmt in ("%Y-%m-%d", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%dT%H:%M:%S%z"):
        try:
            dt = datetime.strptime(text, fmt)
            return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
        except ValueError:
            continue
    return None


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


class _Agg:
    """Mutable accumulator for one group (overall or a single bucket)."""

    __slots__ = ("games", "win", "draw", "loss", "decisive", "acc_sum", "acc_n",
                 "blunder", "mistake", "inaccuracy")

    def __init__(self) -> None:
        self.games = 0
        self.win = self.draw = self.loss = self.decisive = 0
        self.acc_sum = 0.0
        self.acc_n = 0
        self.blunder = self.mistake = self.inaccuracy = 0

    def add(self, *, bucket: str | None, accuracy: float | None, mc: dict) -> None:
        self.games += 1
        if bucket == "win":
            self.win += 1
        elif bucket == "loss":
            self.loss += 1
        elif bucket == "draw":
            self.draw += 1
        if accuracy is not None:
            self.acc_sum += accuracy
            self.acc_n += 1
        self.blunder += int(mc.get("blunder") or 0)
        self.mistake += int(mc.get("mistake") or 0)
        self.inaccuracy += int(mc.get("inaccuracy") or 0)

    def absorb(self, other: _Agg) -> None:
        self.games += other.games
        self.win += other.win
        self.draw += other.draw
        self.loss += other.loss
        self.acc_sum += other.acc_sum
        self.acc_n += other.acc_n
        self.blunder += other.blunder
        self.mistake += other.mistake
        self.inaccuracy += other.inaccuracy

    def summary(self) -> dict[str, Any]:
        decided = self.win + self.draw + self.loss
        score_pct = round(100.0 * (self.win + 0.5 * self.draw) / decided, 1) if decided else None
        win_pct = round(100.0 * self.win / decided, 1) if decided else None
        avg_acc = round(self.acc_sum / self.acc_n, 1) if self.acc_n else None
        return {
            "games": self.games,
            "record": {"win": self.win, "draw": self.draw, "loss": self.loss},
            "decided_games": decided,
            "score_pct": score_pct,
            "win_pct": win_pct,
            "avg_accuracy": avg_acc,
            "mistake_totals": {
                "blunder": self.blunder,
                "mistake": self.mistake,
                "inaccuracy": self.inaccuracy,
            },
            "mistakes_per_game": round((self.blunder + self.mistake) / self.games, 2) if self.games else None,
            "blunders_per_game": round(self.blunder / self.games, 2) if self.games else None,
            "inaccuracies_per_game": round(self.inaccuracy / self.games, 2) if self.games else None,
        }


def _grouped_summaries(groups: dict[str, _Agg], *, key_name: str, limit: int = 12) -> list[dict[str, Any]]:
    rows = [{key_name: label, **agg.summary()} for label, agg in groups.items()]
    rows.sort(key=lambda r: (-int(r["games"]), str(r[key_name])))
    return rows[:limit]


def _rank_strengths_weaknesses(
    rows: list[dict[str, Any]],
    *,
    key_name: str,
    min_games: int,
) -> tuple[list[dict], list[dict]]:
    """Score-then-accuracy ranking among groups with a meaningful sample."""
    eligible = [r for r in rows if int(r["games"]) >= min_games and r["score_pct"] is not None]

    def sort_key(r: dict) -> tuple:
        return (r["score_pct"], r["avg_accuracy"] if r["avg_accuracy"] is not None else -1.0)

    ranked = sorted(eligible, key=sort_key, reverse=True)
    strengths = [
        {"label": r[key_name], "games": r["games"], "score_pct": r["score_pct"],
         "avg_accuracy": r["avg_accuracy"], "record": r["record"]}
        for r in ranked
        if r["score_pct"] >= 55.0
    ][:5]
    weaknesses = [
        {"label": r[key_name], "games": r["games"], "score_pct": r["score_pct"],
         "avg_accuracy": r["avg_accuracy"], "record": r["record"]}
        for r in reversed(ranked)
        if r["score_pct"] <= 45.0
    ][:5]
    return strengths, weaknesses


def build_performance_query(
    db: Session,
    client_id: str,
    *,
    color: str | None = None,
    time_class: str | None = None,
    source: str | None = None,
    since: str | None = None,
    until: str | None = None,
    opening: str | None = None,
    structure_id: str | None = None,
    min_games: int = DEFAULT_MIN_GAMES,
    limit: int = 500,
) -> dict[str, Any]:
    """Aggregate filtered snapshots into performance insights.

    Filters: color (white|black), time_class (e.g. rapid/blitz), source (chesscom|lichess),
    since/until (YYYY-MM-DD), opening (name/hierarchy substring), structure_id.
    """
    cid = client_id.strip()
    limit = max(1, min(int(limit), 1000))
    color_f = (color or "").strip().lower() or None
    tc_f = (time_class or "").strip().lower() or None
    src_f = (source or "").strip().lower() or None
    opening_f = (opening or "").strip().lower() or None
    structure_f = (structure_id or "").strip().lower() or None
    since_dt = _parse_date(since)
    until_dt = _parse_date(until)
    min_games = max(1, int(min_games))

    stmt = (
        select(ImportedGame)
        .where(
            ImportedGame.client_id == cid,
            ImportedGame.analysis_complete.is_(True),
        )
        .order_by(ImportedGame.played_at.desc().nullslast(), ImportedGame.created_at.desc())
        .limit(limit)
    )
    if src_f:
        stmt = stmt.where(ImportedGame.source == src_f)
    if tc_f:
        stmt = stmt.where(ImportedGame.time_class == tc_f)

    games = list(db.execute(stmt).scalars().all())

    overall = _Agg()
    by_color: dict[str, _Agg] = defaultdict(_Agg)
    by_time_class: dict[str, _Agg] = defaultdict(_Agg)
    by_opening_root: dict[str, _Agg] = defaultdict(_Agg)
    by_variation: dict[str, _Agg] = defaultdict(_Agg)
    by_structure: dict[str, _Agg] = defaultdict(_Agg)
    phase_mistakes: dict[str, dict[str, int]] = {
        "opening": defaultdict(int),
        "middlegame": defaultdict(int),
        "endgame": defaultdict(int),
    }

    matched = 0
    skipped_no_snapshot = 0
    for game in games:
        snap = load_snapshot(db, game)
        if not snap:
            skipped_no_snapshot += 1
            continue

        user_color = str(snap.get("user_color") or "unknown")
        if color_f and user_color != color_f:
            continue

        if since_dt is not None and game.played_at is not None and game.played_at < since_dt:
            continue
        if until_dt is not None and game.played_at is not None and game.played_at > until_dt:
            continue

        path_labels = _opening_path_labels(snap, game)
        if opening_f:
            label_text = " ".join(path_labels).lower() + " " + _opening_label(snap, game).lower()
            if opening_f not in label_text:
                continue

        structures = [str(e.get("structure_id") or "").lower() for e in (snap.get("structures_reached") or [])]
        if structure_f and structure_f not in structures:
            continue

        bucket = _result_bucket(game.result, user_color)
        accuracy = _color_accuracy(snap, user_color)
        mc = snap.get("mistake_counts") or {}

        matched += 1
        overall.add(bucket=bucket, accuracy=accuracy, mc=mc)
        by_color[user_color].add(bucket=bucket, accuracy=accuracy, mc=mc)
        by_time_class[(game.time_class or "unknown").lower()].add(bucket=bucket, accuracy=accuracy, mc=mc)

        root = path_labels[0] if path_labels else _opening_label(snap, game)
        leaf = path_labels[-1] if path_labels else root
        by_opening_root[root].add(bucket=bucket, accuracy=accuracy, mc=mc)
        if leaf and leaf != root:
            by_variation[leaf].add(bucket=bucket, accuracy=accuracy, mc=mc)

        seen_structs: set[str] = set()
        for sid in structures:
            if not sid or sid in seen_structs:
                continue
            seen_structs.add(sid)
            by_structure[sid].add(bucket=bucket, accuracy=accuracy, mc=mc)

        for phase, tags in (snap.get("phase_mistakes") or {}).items():
            if phase not in phase_mistakes or not isinstance(tags, dict):
                continue
            for tag, count in tags.items():
                phase_mistakes[phase][str(tag)] += int(count or 0)

    opening_rows = _grouped_summaries(by_opening_root, key_name="opening")
    variation_rows = _grouped_summaries(by_variation, key_name="variation")
    structure_rows = _grouped_summaries(by_structure, key_name="structure_id")

    op_strengths, op_weaknesses = _rank_strengths_weaknesses(
        opening_rows, key_name="opening", min_games=min_games
    )
    st_strengths, st_weaknesses = _rank_strengths_weaknesses(
        structure_rows, key_name="structure_id", min_games=min_games
    )

    insights: list[str] = []
    if matched == 0:
        insights.append("No analyzed games match these filters. Loosen the filters or sync/analyze more games.")
    else:
        ov = overall.summary()
        insights.append(
            f"{matched} game(s) matched: {ov['record']['win']}W-{ov['record']['draw']}D-"
            f"{ov['record']['loss']}L"
            + (f", {ov['score_pct']}% score" if ov["score_pct"] is not None else "")
            + (f", {ov['avg_accuracy']}% avg accuracy" if ov["avg_accuracy"] is not None else "")
            + "."
        )
        if op_strengths:
            top = op_strengths[0]
            insights.append(
                f"Best opening (≥{min_games} games): {top['label']} — {top['score_pct']}% over {top['games']}."
            )
        if op_weaknesses:
            low = op_weaknesses[0]
            insights.append(
                f"Weakest opening (≥{min_games} games): {low['label']} — {low['score_pct']}% over {low['games']}."
            )
        if matched < min_games:
            insights.append(
                f"Only {matched} game(s) in this slice — below the {min_games}-game threshold, "
                "so strengths/weaknesses are not reliable yet."
            )

    return {
        "query_version": QUERY_VERSION,
        "generated_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "filters_applied": {
            "color": color_f,
            "time_class": tc_f,
            "source": src_f,
            "since": since,
            "until": until,
            "opening": opening_f,
            "structure_id": structure_f,
            "min_games": min_games,
            "limit": limit,
        },
        "games_matched": matched,
        "games_scanned": len(games),
        "skipped_no_snapshot": skipped_no_snapshot,
        "overall": overall.summary(),
        "by_color": {c: a.summary() for c, a in sorted(by_color.items())},
        "by_time_class": {t: a.summary() for t, a in sorted(by_time_class.items())},
        "by_opening": opening_rows,
        "by_variation": variation_rows,
        "by_structure": structure_rows,
        "phase_mistakes": {ph: dict(c) for ph, c in phase_mistakes.items()},
        "strengths": {"openings": op_strengths, "structures": st_strengths},
        "weaknesses": {"openings": op_weaknesses, "structures": st_weaknesses},
        "insights": insights,
    }
