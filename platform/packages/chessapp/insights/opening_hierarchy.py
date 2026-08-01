"""Parse Lichess-style opening names into cumulative hierarchy paths."""

from __future__ import annotations

from typing import Any

_ROOT_SUFFIXES = (" Defense", " Game", " Opening", " Gambit")
_COMMENT_MARKERS = (
    " isn't ",
    " don't ",
    " won't ",
    " trading ",
    " winning a tempo",
    " met with",
)


def is_plausible_opening_name(name: str) -> bool:
    """Reject PGN comments and other non-opening text stored as opening names."""
    text = (name or "").strip().strip("=")
    if not text or len(text) < 2:
        return False
    if len(text) > 120:
        return False
    lower = text.lower()
    if any(marker in lower for marker in _COMMENT_MARKERS):
        return False
    if text.count(".") >= 2 and ":" not in text and "," not in text:
        return False
    return True


def normalize_opening_name(name: str) -> str:
    """
    Clean chess.com / PGN opening labels into Lichess-style names.

    '= Sicilian Defense, Dragon Variation =' -> 'Sicilian Defense: Dragon Variation'
    '= Sicilian - Staunton-Cochrane variation =' -> 'Sicilian: Staunton-Cochrane variation'
    """
    text = (name or "").strip()
    if not text:
        return ""
    while text.startswith("="):
        text = text[1:].strip()
    while text.endswith("="):
        text = text[:-1].strip()
    if not is_plausible_opening_name(text):
        return ""

    if ":" not in text and "," in text:
        head, tail = text.split(",", 1)
        head, tail = head.strip(), tail.strip()
        if head and tail:
            text = f"{head}: {tail}"

    if ":" not in text and " - " in text:
        head, tail = text.split(" - ", 1)
        head, tail = head.strip(), tail.strip()
        if head and tail:
            text = f"{head}: {tail}"

    return text


def path_without_redundant_short(path: list[str]) -> list[str]:
    """Drop synthetic short root when the full defense name follows (Sicilian -> Sicilian Defense)."""
    if len(path) >= 2:
        short = opening_root_short(path[1])
        if short == path[0]:
            return path[1:]
    return path


def opening_variation_display_label(path_label: str, *, root: str) -> str | None:
    if path_label == root:
        return "Main line"
    if path_label in ("__other__", "__other_variations__"):
        return "Other variations"
    return None


def build_opening_tree_variation_rows(
    root: str,
    agg_by_label: dict[str, Any],
    *,
    min_games: int,
) -> list[dict[str, Any]]:
    """
    Drill-down rows for one opening family.

    Variations with fewer than min_games are rolled into a single Other variations row.
    """
    from chessapp.insights.opening_identity import variation_label_for_display
    from chessapp.insights.performance_query import _Agg

    qualifying: list[dict[str, Any]] = []
    other_roll = _Agg()

    for path_label, agg in sorted(
        agg_by_label.items(),
        key=lambda x: (-x[1].games, len(x[0]), x[0]),
    ):
        if int(agg.games) >= min_games:
            is_main_line = path_label == root
            is_other_line = path_label == "__other__"
            if is_other_line:
                variation_name = root
            elif is_main_line:
                variation_name = root
            else:
                variation_name = normalize_opening_name(path_label) or path_label
            display = opening_variation_display_label(path_label, root=root)
            variation_label = display or variation_label_for_display(root, path_label)
            qualifying.append(
                {
                    "variation": variation_name,
                    "display_label": display,
                    "variation_label": variation_label,
                    "is_main_line": is_main_line,
                    "is_other_line": is_other_line,
                    "depth": len(parse_opening_hierarchy(variation_name)),
                    **agg.summary(),
                }
            )
        else:
            other_roll.absorb(agg)

    if other_roll.games > 0:
        qualifying.append(
            {
                "variation": root,
                "display_label": "Other variations",
                "variation_label": "Other variations",
                "is_main_line": False,
                "is_other_line": False,
                "is_other_variation": True,
                "depth": 1,
                **other_roll.summary(),
            }
        )

    qualifying.sort(
        key=lambda row: (-int(row["games"]), row.get("display_label") or row.get("variation_label") or row["variation"])
    )
    return qualifying


def opening_root_short(label: str) -> str | None:
    """E.g. 'Sicilian Defense' -> 'Sicilian' for parent-level stats."""
    text = (label or "").strip()
    if not text:
        return None
    for suffix in _ROOT_SUFFIXES:
        if text.endswith(suffix):
            short = text[: -len(suffix)].strip()
            return short if short and short != text else None
    return None


def parse_opening_hierarchy(name: str) -> list[str]:
    """
    Build cumulative labels from a Lichess/chess-openings style name.

    'Sicilian Defense: Dragon Variation, Yugoslav Attack'
    -> [
      'Sicilian',
      'Sicilian Defense',
      'Sicilian Defense: Dragon Variation',
      'Sicilian Defense: Dragon Variation, Yugoslav Attack',
    ]
    """
    text = normalize_opening_name(name)
    if not text:
        return []

    if ":" not in text:
        path = [text]
        short = opening_root_short(text)
        if short and short not in path:
            path.insert(0, short)
        return path

    root, rest = text.split(":", 1)
    root = root.strip()
    parts = [p.strip() for p in rest.split(",") if p.strip()]

    path: list[str] = []
    short = opening_root_short(root)
    if short:
        path.append(short)
    path.append(root)

    for i, part in enumerate(parts):
        if i == 0:
            path.append(f"{root}: {part}")
        else:
            path.append(f"{path[-1]}, {part}")

    seen: set[str] = set()
    out: list[str] = []
    for label in path:
        if label and label not in seen:
            seen.add(label)
            out.append(label)
    return out


def build_canonical_opening(name: str, eco: str) -> dict:
    """Build canonical opening from a name string (prefer resolve_opening_identity when possible)."""
    from chessapp.insights.opening_identity import resolve_opening_identity

    return resolve_opening_identity(name=name, eco=eco)
