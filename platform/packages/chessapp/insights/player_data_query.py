"""Dynamic player-data query — composable filters, group_by, and color slices."""

from __future__ import annotations

from collections import Counter, defaultdict
from datetime import datetime, timezone
from typing import Any

from sqlalchemy.orm import Session

from chessapp.analysis.enrichment.chess_structure.theory import spec_for_id
from chessapp.insights.opening_identity import (
    UNCLASSIFIED_FAMILY,
    UNRESOLVED_FAMILY,
    is_opening_family,
    opening_tree_keys,
)
from chessapp.insights.opening_hierarchy import build_opening_tree_variation_rows
from chessapp.insights.performance_query import (
    DEFAULT_MIN_GAMES,
    _Agg,
    _color_accuracy,
    _grouped_summaries,
    _opening_label,
    _opening_path_labels,
    _parse_date,
    _rank_strengths_weaknesses,
    _result_bucket,
    build_performance_query,
)
from chessapp.insights.coach_library_brief import build_coach_library_brief, build_coach_player_report
from chessapp.insights.player_report import build_player_report

QUERY_VERSION = 2

VALID_GROUP_BY = frozenset(
    {"opening", "variation", "structure", "color", "time_class", "opening_tree"}
)


def fetch_query_games(
    db: Session,
    client_id: str,
    *,
    limit: int,
    time_class: str | None = None,
    source: str | None = None,
) -> list:
    """Most recent analyzed games for a query window (SQL filters only)."""
    from sqlalchemy import select

    from chessapp.games.models import ImportedGame

    stmt = (
        select(ImportedGame)
        .where(
            ImportedGame.client_id == client_id.strip(),
            ImportedGame.analysis_complete.is_(True),
        )
        .order_by(ImportedGame.played_at.desc().nullslast(), ImportedGame.created_at.desc())
        .limit(max(1, min(int(limit), 1000)))
    )
    if source:
        stmt = stmt.where(ImportedGame.source == source)
    if time_class:
        stmt = stmt.where(ImportedGame.time_class == time_class)
    return list(db.execute(stmt).scalars().all())


def _structure_display(structure_id: str) -> str:
    spec = spec_for_id(structure_id)
    return spec.name if spec else structure_id.replace("_", " ").title()


def _game_matches_filters(
    game,
    snap: dict,
    *,
    color_f: str | None,
    since_dt,
    until_dt,
    opening_f: str | None,
    structure_f: str | None,
) -> bool:
    user_color = str(snap.get("user_color") or "unknown")
    if color_f and user_color != color_f:
        return False
    if since_dt is not None and game.played_at is not None and game.played_at < since_dt:
        return False
    if until_dt is not None and game.played_at is not None and game.played_at > until_dt:
        return False
    if opening_f:
        path_labels = _opening_path_labels(snap, game)
        label_text = " ".join(path_labels).lower() + " " + _opening_label(snap, game).lower()
        if opening_f not in label_text:
            return False
    if structure_f:
        structures = [
            str(e.get("structure_id") or "").lower()
            for e in (snap.get("structures_reached") or [])
        ]
        if structure_f not in structures:
            return False
    return True


def _games_matching_filters(
    games: list,
    db: Session,
    *,
    color_f: str | None,
    since_dt,
    until_dt,
    opening_f: str | None,
    structure_f: str | None,
) -> list:
    from chessapp.insights.snapshot_service import load_snapshot

    matched: list = []
    for game in games:
        snap = load_snapshot(db, game)
        if not snap:
            continue
        if _game_matches_filters(
            game,
            snap,
            color_f=color_f,
            since_dt=since_dt,
            until_dt=until_dt,
            opening_f=opening_f,
            structure_f=structure_f,
        ):
            matched.append(game)
    return matched


def _aggregate_games(
    games: list,
    db: Session,
    *,
    color_f: str | None,
    since_dt,
    until_dt,
    opening_f: str | None,
    structure_f: str | None,
    group_by: set[str],
    row_limit: int,
    min_games: int = DEFAULT_MIN_GAMES,
) -> dict[str, Any]:
    from chessapp.insights.snapshot_service import load_snapshot

    overall = _Agg()
    by_color: dict[str, _Agg] = defaultdict(_Agg)
    by_time_class: dict[str, _Agg] = defaultdict(_Agg)
    by_opening_root: dict[str, _Agg] = defaultdict(_Agg)
    by_variation: dict[str, _Agg] = defaultdict(_Agg)
    by_structure: dict[str, _Agg] = defaultdict(_Agg)
    opening_variation: dict[str, dict[str, _Agg]] = defaultdict(lambda: defaultdict(_Agg))
    phase_mistakes: dict[str, dict[str, int]] = {
        "opening": defaultdict(int),
        "middlegame": defaultdict(int),
        "endgame": defaultdict(int),
    }
    missed_motifs: Counter[str] = Counter()
    motifs_by_structure: dict[str, Counter[str]] = defaultdict(Counter)

    matched = 0
    skipped_no_snapshot = 0

    for game in games:
        snap = load_snapshot(db, game)
        if not snap:
            skipped_no_snapshot += 1
            continue

        if not _game_matches_filters(
            game,
            snap,
            color_f=color_f,
            since_dt=since_dt,
            until_dt=until_dt,
            opening_f=opening_f,
            structure_f=structure_f,
        ):
            continue

        user_color = str(snap.get("user_color") or "unknown")
        bucket = _result_bucket(game.result, user_color)
        accuracy = _color_accuracy(snap, user_color)
        mc = snap.get("mistake_counts") or {}

        matched += 1
        overall.add(bucket=bucket, accuracy=accuracy, mc=mc)

        if "color" in group_by:
            by_color[user_color].add(bucket=bucket, accuracy=accuracy, mc=mc)
        if "time_class" in group_by:
            by_time_class[(game.time_class or "unknown").lower()].add(
                bucket=bucket, accuracy=accuracy, mc=mc
            )

        root, leaf = opening_tree_keys(snap, game)
        if root == UNCLASSIFIED_FAMILY:
            leaf = UNRESOLVED_FAMILY
        elif not is_opening_family(root):
            root, leaf = UNCLASSIFIED_FAMILY, UNRESOLVED_FAMILY
        if "opening" in group_by or "opening_tree" in group_by:
            by_opening_root[root].add(bucket=bucket, accuracy=accuracy, mc=mc)
        if "variation" in group_by or "opening_tree" in group_by:
            if root not in (UNCLASSIFIED_FAMILY, "__unresolved__"):
                by_variation[leaf if leaf != root else _opening_label(snap, game)].add(
                    bucket=bucket, accuracy=accuracy, mc=mc
                )
        if "opening_tree" in group_by:
            opening_variation[root][leaf].add(bucket=bucket, accuracy=accuracy, mc=mc)

        structures = [
            str(e.get("structure_id") or "").lower()
            for e in (snap.get("structures_reached") or [])
        ]
        if "structure" in group_by:
            seen_structs: set[str] = set()
            for sid in structures:
                if not sid or sid in seen_structs:
                    continue
                seen_structs.add(sid)
                by_structure[sid].add(bucket=bucket, accuracy=accuracy, mc=mc)

        for m in snap.get("top_motifs") or []:
            motif = str(m.get("motif") or "").strip()
            n = int(m.get("count") or 0)
            if motif and n > 0:
                missed_motifs[motif] += n
                for sid in structures:
                    if sid:
                        motifs_by_structure[sid][motif] += n

        for phase, tags in (snap.get("phase_mistakes") or {}).items():
            if phase not in phase_mistakes or not isinstance(tags, dict):
                continue
            for tag, count in tags.items():
                phase_mistakes[phase][str(tag)] += int(count or 0)

    opening_rows = _grouped_summaries(by_opening_root, key_name="opening", limit=row_limit)
    variation_rows = _grouped_summaries(by_variation, key_name="variation", limit=row_limit)
    for row in variation_rows:
        row["label_type"] = "variation"
    structure_rows = [
        {
            "structure_id": row["structure_id"],
            "name": _structure_display(str(row["structure_id"])),
            **{k: v for k, v in row.items() if k != "structure_id"},
        }
        for row in _grouped_summaries(by_structure, key_name="structure_id", limit=row_limit)
    ]

    opening_tree: list[dict[str, Any]] = []
    if "opening_tree" in group_by:
        for root in sorted(
            opening_variation.keys(),
            key=lambda r: (-sum(a.games for a in opening_variation[r].values()), r),
        )[:row_limit]:
            root_agg = by_opening_root.get(root)
            if not root_agg or int(root_agg.games) < min_games:
                continue
            if root != UNCLASSIFIED_FAMILY and not is_opening_family(root):
                continue
            display_opening = (
                "Unclassified openings" if root == UNCLASSIFIED_FAMILY else root
            )
            variations = build_opening_tree_variation_rows(
                root,
                opening_variation[root],
                min_games=min_games,
            )
            opening_tree.append(
                {
                    "opening": display_opening,
                    "family": root,
                    **root_agg.summary(),
                    "variations": variations[:row_limit],
                }
            )

    motifs_by_structure_rows = [
        {
            "structure_id": sid,
            "name": _structure_display(sid),
            "motifs": [
                {"motif": m, "count": c}
                for m, c in ctr.most_common(5)
            ],
        }
        for sid, ctr in sorted(
            motifs_by_structure.items(),
            key=lambda x: (-sum(x[1].values()), x[0]),
        )[:row_limit]
        if ctr
    ]

    return {
        "games_matched": matched,
        "skipped_no_snapshot": skipped_no_snapshot,
        "overall": overall.summary(),
        "by_color": {c: a.summary() for c, a in sorted(by_color.items())}
        if "color" in group_by
        else {},
        "by_time_class": {t: a.summary() for t, a in sorted(by_time_class.items())}
        if "time_class" in group_by
        else {},
        "by_opening": opening_rows if "opening" in group_by else [],
        "by_variation": variation_rows if "variation" in group_by else [],
        "by_structure": structure_rows if "structure" in group_by else [],
        "opening_tree": opening_tree,
        "missed_motifs": [
            {"motif": m, "count": c} for m, c in missed_motifs.most_common(row_limit)
        ],
        "motifs_by_structure": motifs_by_structure_rows,
        "phase_mistakes": {ph: dict(c) for ph, c in phase_mistakes.items()},
    }


def _rank_slice_openings(slice_data: dict[str, Any], *, min_games: int) -> dict[str, Any]:
    var_rows = slice_data.get("by_variation") or []
    st_rows = slice_data.get("by_structure") or []
    v_str, v_weak = _rank_strengths_weaknesses(
        var_rows, key_name="variation", min_games=min_games
    )
    s_str, s_weak = _rank_strengths_weaknesses(
        st_rows, key_name="structure_id", min_games=min_games
    )
    return {
        "variation_strengths": v_str,
        "variation_weaknesses": v_weak,
        "structure_strengths": s_str,
        "structure_weaknesses": s_weak,
    }


def build_player_data_query(
    db: Session,
    client_id: str,
    spec: dict[str, Any],
) -> dict[str, Any]:
    """
    Execute a composable player-data query from a JSON spec.

    Spec shape:
      filters: { color?, time_class?, source?, since?, until?, opening?, structure_id? }
      limit, min_games, group_by: list[str], split_by_color: bool,
      include: list[str]  # performance | player_report | study_queue
      row_limit: int
    """
    cid = client_id.strip()
    filters = spec.get("filters") if isinstance(spec.get("filters"), dict) else {}
    limit = max(1, min(int(spec.get("limit") or 500), 1000))
    min_games = max(1, min(int(spec.get("min_games") or DEFAULT_MIN_GAMES), 50))
    row_limit = max(1, min(int(spec.get("row_limit") or 20), 50))
    split_by_color = bool(spec.get("split_by_color"))
    include = [str(x) for x in (spec.get("include") or ["performance"]) if x]

    raw_group_by = spec.get("group_by") or ["opening", "variation", "structure", "opening_tree"]
    group_by: set[str] = set()
    for g in raw_group_by:
        g = str(g).strip().lower()
        if g in VALID_GROUP_BY:
            group_by.add(g)
    if not group_by:
        group_by = {"opening", "variation", "structure"}

    color_f = (filters.get("color") or "").strip().lower() or None
    tc_f = (filters.get("time_class") or "").strip().lower() or None
    src_f = (filters.get("source") or "").strip().lower() or None
    opening_f = (filters.get("opening") or "").strip().lower() or None
    structure_f = (filters.get("structure_id") or "").strip().lower() or None
    since_dt = _parse_date(filters.get("since"))
    until_dt = _parse_date(filters.get("until"))

    games = fetch_query_games(
        db, cid, limit=limit, time_class=tc_f, source=src_f
    )
    scope_label = str(spec.get("scope_label") or "").strip() or None

    slices: dict[str, Any] = {}
    if split_by_color and color_f is None:
        for slice_key, slice_color in (("all", None), ("white", "white"), ("black", "black")):
            slices[slice_key] = _aggregate_games(
                games,
                db,
                color_f=slice_color,
                since_dt=since_dt,
                until_dt=until_dt,
                opening_f=opening_f,
                structure_f=structure_f,
                group_by=group_by,
                row_limit=row_limit,
                min_games=min_games,
            )
    else:
        slices["all"] = _aggregate_games(
            games,
            db,
            color_f=color_f,
            since_dt=since_dt,
            until_dt=until_dt,
            opening_f=opening_f,
            structure_f=structure_f,
            group_by=group_by,
            row_limit=row_limit,
            min_games=min_games,
        )

    primary = slices.get("all") or next(iter(slices.values()))
    matched = int(primary.get("games_matched") or 0)

    repertoire_by_color: dict[str, Any] = {}
    if split_by_color:
        for color_key in ("white", "black"):
            sl = slices.get(color_key)
            if not sl:
                continue
            repertoire_by_color[color_key] = {
                "user_color": color_key,
                "games_matched": sl.get("games_matched"),
                "overall": sl.get("overall"),
                "opening_tree": sl.get("opening_tree"),
                "by_variation": sl.get("by_variation"),
                "by_structure": sl.get("by_structure"),
                "missed_motifs": sl.get("missed_motifs"),
                "motifs_by_structure": sl.get("motifs_by_structure"),
                **_rank_slice_openings(sl, min_games=min_games),
            }

    out: dict[str, Any] = {
        "query_version": QUERY_VERSION,
        "generated_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "spec_applied": {
            "scope_label": scope_label,
            "filters": {
                "color": color_f,
                "time_class": tc_f,
                "source": src_f,
                "since": filters.get("since"),
                "until": filters.get("until"),
                "opening": opening_f,
                "structure_id": structure_f,
            },
            "limit": limit,
            "min_games": min_games,
            "group_by": sorted(group_by),
            "split_by_color": split_by_color,
            "include": include,
            "row_limit": row_limit,
        },
        "games_scanned": len(games),
        "slices": slices,
        "repertoire_by_color": repertoire_by_color,
    }

    player_report_full: dict[str, Any] | None = None
    if "player_report" in include or "study_queue" in include:
        report_games = _games_matching_filters(
            games,
            db,
            color_f=color_f,
            since_dt=since_dt,
            until_dt=until_dt,
            opening_f=opening_f,
            structure_f=structure_f,
        )
        player_report_full = build_player_report(
            db,
            cid,
            limit=limit,
            games=report_games,
            scope_label=scope_label,
        )
        out["player_report"] = build_coach_player_report(player_report_full)
        if int(player_report_full.get("pending_snapshot") or 0) > 0:
            out["player_report"]["pending_snapshot"] = player_report_full["pending_snapshot"]

    out["coach_brief"] = build_coach_library_brief(
        {**out, "player_report": player_report_full or {}}
    )

    # Back-compat flat performance block (same shape as build_performance_query)
    if "performance" in include and not split_by_color and len(slices) == 1:
        out["performance"] = build_performance_query(
            db,
            cid,
            color=color_f,
            time_class=tc_f,
            source=src_f,
            since=filters.get("since"),
            until=filters.get("until"),
            opening=opening_f,
            structure_id=structure_f,
            min_games=min_games,
            limit=limit,
        )

    return out
