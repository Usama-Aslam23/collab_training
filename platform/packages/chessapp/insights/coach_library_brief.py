"""Compact library report for the coach LLM — relevant fields only, no noise."""

from __future__ import annotations

from typing import Any

# Stats the coach should cite; omit mistake totals / per-game error rates.
_ROW_STAT_KEYS = frozenset(
    {
        "games",
        "record",
        "score_pct",
        "win_pct",
        "avg_accuracy",
        "decided_games",
    }
)
_ROW_LABEL_KEYS = frozenset(
    {
        "variation",
        "opening",
        "structure_id",
        "name",
        "depth",
        "label",
        "eco",
        "motif",
        "count",
        "motifs",
    }
)


def _trim_stat_row(row: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(row, dict):
        return {}
    out: dict[str, Any] = {}
    for k, v in row.items():
        if k in _ROW_STAT_KEYS or k in _ROW_LABEL_KEYS:
            out[k] = v
        elif k == "variations" and isinstance(v, list):
            out[k] = [_trim_stat_row(x) for x in v if isinstance(x, dict)]
    return out


def _trim_overall(overall: dict[str, Any] | None) -> dict[str, Any]:
    if not isinstance(overall, dict):
        return {}
    return {
        k: overall[k]
        for k in ("games", "record", "score_pct", "avg_accuracy")
        if k in overall
    }


def _compact_color_block(block: dict[str, Any] | None) -> dict[str, Any]:
    if not isinstance(block, dict) or not block:
        return {}
    return {
        "games_matched": block.get("games_matched"),
        "record": _trim_overall(block.get("overall")),
        "opening_tree": [
            _trim_stat_row(t) for t in (block.get("opening_tree") or []) if isinstance(t, dict)
        ],
        "variations": [
            _trim_stat_row(v) for v in (block.get("by_variation") or []) if isinstance(v, dict)
        ],
        "structures": [
            _trim_stat_row(s) for s in (block.get("by_structure") or []) if isinstance(s, dict)
        ],
        "missed_motifs": block.get("missed_motifs") or [],
        "motifs_by_structure": block.get("motifs_by_structure") or [],
        "variation_strengths": block.get("variation_strengths") or [],
        "variation_weaknesses": block.get("variation_weaknesses") or [],
        "structure_strengths": block.get("structure_strengths") or [],
        "structure_weaknesses": block.get("structure_weaknesses") or [],
    }


def _compact_slice(slice_data: dict[str, Any] | None) -> dict[str, Any]:
    if not isinstance(slice_data, dict):
        return {}
    return _compact_color_block(
        {
            "games_matched": slice_data.get("games_matched"),
            "overall": slice_data.get("overall"),
            "opening_tree": slice_data.get("opening_tree"),
            "by_variation": slice_data.get("by_variation"),
            "by_structure": slice_data.get("by_structure"),
            "missed_motifs": slice_data.get("missed_motifs"),
            "motifs_by_structure": slice_data.get("motifs_by_structure"),
        }
    )


def build_coach_player_report(full: dict[str, Any]) -> dict[str, Any]:
    """Trim a full player_report dict for coach consumption."""
    openings = []
    for row in full.get("top_openings") or []:
        if not isinstance(row, dict):
            continue
        results = row.get("results") or {}
        if isinstance(results, dict):
            w = int(results.get("win") or 0)
            d = int(results.get("draw") or 0)
            l = int(results.get("loss") or 0)
            decided = w + d + l
            score = round(100.0 * (w + 0.5 * d) / decided, 1) if decided else None
        else:
            score = None
        openings.append(
            {
                "name": row.get("name"),
                "eco": row.get("eco"),
                "games": row.get("count"),
                "score_pct": score,
            }
        )

    structures = []
    for row in full.get("structures_habits") or []:
        if not isinstance(row, dict):
            continue
        structures.append(
            {
                "name": row.get("name"),
                "games": row.get("games"),
                "record": row.get("record"),
                "score_pct": row.get("score_pct"),
                "avg_accuracy": row.get("avg_accuracy"),
            }
        )

    return {
        "scope_label": full.get("scope_label"),
        "games_with_snapshot": full.get("games_with_snapshot"),
        "missed_motifs": full.get("top_motifs") or [],
        "openings": openings,
        "structures": structures,
        "study_queue": (full.get("study_queue") or [])[:5],
    }


def build_coach_library_brief(query_out: dict[str, Any]) -> dict[str, Any]:
    """
    Coach-facing library summary from a full player-data query result.

    Omits raw slices, phase mistake dumps, mistake totals, and duplicate aggregates.
    """
    spec = query_out.get("spec_applied") if isinstance(query_out.get("spec_applied"), dict) else {}
    slices = query_out.get("slices") if isinstance(query_out.get("slices"), dict) else {}
    primary = slices.get("all") or (next(iter(slices.values()), None) if slices else None) or {}

    brief: dict[str, Any] = {
        "scope_label": spec.get("scope_label"),
        "games_matched": primary.get("games_matched"),
        "record": _trim_overall(primary.get("overall")),
    }

    rbc = query_out.get("repertoire_by_color")
    if isinstance(rbc, dict) and rbc:
        if rbc.get("white"):
            brief["as_white"] = _compact_color_block(rbc["white"])
        if rbc.get("black"):
            brief["as_black"] = _compact_color_block(rbc["black"])
    elif primary:
        brief["library"] = _compact_slice(primary)

    pr = query_out.get("player_report")
    if isinstance(pr, dict):
        coach_pr = build_coach_player_report(pr)
        if coach_pr.get("study_queue"):
            brief["study_queue"] = coach_pr["study_queue"]

    return brief
