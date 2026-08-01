"""Coach-facing summaries of raw position features (pawn geometry only)."""

from __future__ import annotations

from typing import Any

# Short glossary for the model — matches extract_position_features keys.
FEATURE_GLOSSARY: dict[str, str] = {
    "isolated_pawns": "Pawn with no friendly pawn on adjacent files.",
    "doubled_pawns": "Two or more friendly pawns on the same file.",
    "passed_pawns": "No enemy pawn can block promotion on same/adjacent files ahead (d-pawn IQP excluded).",
    "backward_pawns": "Not isolated; no friendly pawn behind on the same file; not defended by a pawn; cannot safely push (push square occupied or attacked).",
    "pawn_chains": "Diagonal supporting chains (e.g. c4-d5).",
    "hanging_pawn_pairs": "Advanced c-d or d-e pair with no friendly pawns on the outside files.",
    "open_files": "No pawns of either color on the file.",
    "semi_open_white": "Only White has a pawn on the file (open for White).",
    "semi_open_black": "Only Black has a pawn on the file (open for Black).",
    "pawn_islands": "Groups of pawns on adjacent files with no gap.",
    "center_locked": "Mutual d/e (or French/KID-style) central pawn blockade.",
    "pawn_majorities": "Extra pawns on queenside or kingside vs opponent.",
}


def _fmt_squares(squares: list[str]) -> list[str]:
    return sorted(squares, key=lambda s: (s[1] if len(s) >= 2 else "", s[0]))


def _fmt_islands(islands: list[list[str]]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for idx, island in enumerate(islands, start=1):
        files = sorted({sq[0] for sq in island if sq})
        out.append({"island": idx, "files": files, "pawns": _fmt_squares(island)})
    return out


def compact_position_features(features: dict[str, Any]) -> dict[str, Any]:
    """Subset of raw features for API/coach (omit duplicate full pawn lists when empty)."""
    compact: dict[str, Any] = {
        "center_locked": bool(features.get("center_locked")),
        "pawn_majorities": features.get("pawn_majorities"),
    }
    for key in (
        "open_files",
        "semi_open_white",
        "semi_open_black",
    ):
        val = features.get(key) or []
        if val:
            compact[key] = list(val)

    for side in ("white", "black"):
        for kind in (
            "isolated_pawns",
            "doubled_pawns",
            "passed_pawns",
            "backward_pawns",
            "pawn_chains",
            "hanging_pawn_pairs",
        ):
            raw_key = f"{kind}_{side}"
            val = features.get(raw_key) or []
            if val:
                compact[raw_key] = val if kind == "pawn_chains" else _fmt_squares(val)

        islands = features.get(f"pawn_islands_{side}") or []
        if islands:
            compact[f"pawn_islands_{side}"] = _fmt_islands(islands)

    return compact


def summarize_position_features(features: dict[str, Any]) -> list[str]:
    """Human-readable bullets for the coach (position explanation, not game review)."""
    lines: list[str] = []

    if features.get("center_locked"):
        lines.append("Center pawn structure is locked (mutual central blockade).")

    maj = features.get("pawn_majorities") or {}
    for wing in ("queenside", "kingside"):
        wing_data = maj.get(wing) or {}
        label = wing_data.get("majority")
        if label:
            w, b = wing_data.get("white", 0), wing_data.get("black", 0)
            lines.append(f"{wing.capitalize()} pawn majority: {label} ({w} vs {b} pawns).")

    open_f = features.get("open_files") or []
    if open_f:
        lines.append(f"Open files: {', '.join(open_f)}.")

    for color, key, label in (
        ("White", "semi_open_white", "semi-open for White"),
        ("Black", "semi_open_black", "semi-open for Black"),
    ):
        files = features.get(key) or []
        if files:
            lines.append(f"{label} (files {', '.join(files)}).")

    for side, color in (("white", "White"), ("black", "Black")):
        iso = features.get(f"isolated_pawns_{side}") or []
        if iso:
            lines.append(f"{color} isolated pawn(s): {', '.join(_fmt_squares(iso))}.")
        dbl = features.get(f"doubled_pawns_{side}") or []
        if dbl:
            lines.append(f"{color} doubled pawn(s): {', '.join(_fmt_squares(dbl))}.")
        passed = features.get(f"passed_pawns_{side}") or []
        if passed:
            lines.append(f"{color} passed pawn(s): {', '.join(_fmt_squares(passed))}.")
        back = features.get(f"backward_pawns_{side}") or []
        if back:
            lines.append(f"{color} backward pawn(s): {', '.join(_fmt_squares(back))}.")
        hang = features.get(f"hanging_pawn_pairs_{side}") or []
        if hang:
            lines.append(f"{color} hanging pawn pair(s): {', '.join(hang)}.")
        chains = features.get(f"pawn_chains_{side}") or []
        if chains:
            lines.append(f"{color} pawn chain(s): {', '.join(chains)}.")
        islands = features.get(f"pawn_islands_{side}") or []
        if len(islands) > 1:
            lines.append(f"{color} has {len(islands)} pawn island(s).")

    if not lines:
        lines.append("No notable pawn weaknesses or file targets detected from pawn placement alone.")
    return lines


def position_features_for_coach(features: dict[str, Any]) -> dict[str, Any]:
    """Bundle for coach precompute and analyze_pawn_structure API."""
    return {
        "compact": compact_position_features(features),
        "summary": summarize_position_features(features),
        "glossary": FEATURE_GLOSSARY,
    }
