"""
Canonical opening identity — one resolver for classification, snapshots, and aggregation.

Every game gets a structured opening record with a validated **family** (grouping key)
and optional **variation**. Variation-only fragments like "Raphael Variation" never
become top-level families; they are resolved via the Lichess catalog or marked unresolved.
"""

from __future__ import annotations

from functools import lru_cache
from typing import Any

from chessapp.insights.knowledge.parser.lichess import LichessOpening, load_lichess_openings
from chessapp.insights.opening_hierarchy import (
    normalize_opening_name,
    parse_opening_hierarchy,
    path_without_redundant_short,
)

# Families end with one of these (Lichess / ECO convention).
_FAMILY_SUFFIXES = (
    " Defense",
    " Game",
    " Opening",
    " Gambit",
    " Countergambit",
    " Declined",
    " Accepted",
)

# Labels ending with these (without a family prefix) are sub-variation fragments only.
_FRAGMENT_SUFFIXES = (" Variation", " System")

UNRESOLVED_FAMILY = "__unresolved__"
UNCLASSIFIED_FAMILY = "__unclassified__"
MAIN_LINE_KEY = "__main__"


def split_lichess_name(name: str) -> tuple[str | None, str | None]:
    """Return (family, variation_tail) from a Lichess-style name."""
    text = normalize_opening_name(name)
    if not text:
        return None, None
    if ":" not in text:
        return (text, None) if is_opening_family(text) else (None, text)
    family, tail = text.split(":", 1)
    family, tail = family.strip(), tail.strip()
    return (family, tail) if family else (None, tail or text)


def is_variation_fragment(label: str) -> bool:
    """True when a label is only a sub-line, not an opening family."""
    text = (label or "").strip()
    if not text or ":" in text:
        return False
    if any(text.endswith(suffix) for suffix in _FAMILY_SUFFIXES):
        return False
    lower = text.lower()
    if lower in {"main line", "normal variation", "quiet variation", "standard variation"}:
        return True
    return any(text.endswith(suffix) for suffix in _FRAGMENT_SUFFIXES)


def is_opening_family(label: str) -> bool:
    """True when a label can stand alone as an opening family row."""
    text = (label or "").strip()
    if not text or ":" in text:
        return False
    if any(text.endswith(suffix) for suffix in _FAMILY_SUFFIXES):
        return True
    if is_variation_fragment(text):
        return False
    parts = text.split()
    if len(parts) >= 3:
        return True
    if len(parts) == 2:
        return any(
            token in text
            for token in ("Gambit", "Indian", "English", "Slav", "Caro", "Sicilian", "Nimzo")
        )
    return False


@lru_cache(maxsize=1)
def _lichess_catalog() -> tuple[dict[str, LichessOpening], dict[str, list[LichessOpening]]]:
    """Exact name index + tail fragment index (text after ':', and last comma segment)."""
    from chessapp.analysis.services.opening.opening_tree import _OPENING_THEORY

    vendor = _OPENING_THEORY / "vendor" / "lichess-openings"
    if not vendor.is_dir():
        return {}, {}
    try:
        rows = load_lichess_openings(cache_dir=vendor, download=False)
    except OSError:
        return {}, {}

    by_name: dict[str, LichessOpening] = {}
    by_tail: dict[str, list[LichessOpening]] = {}
    for row in rows:
        by_name[row.name.lower()] = row
        lower = row.name.lower()
        by_tail.setdefault(lower, []).append(row)
        if ":" in row.name:
            tail = row.name.split(":", 1)[1].strip().lower()
            by_tail.setdefault(tail, []).append(row)
            if "," in tail:
                last = tail.rsplit(",", 1)[-1].strip()
                by_tail.setdefault(last, []).append(row)
    return by_name, by_tail


def _pick_lichess_match(
    hits: list[LichessOpening],
    *,
    eco: str = "",
    family_hint: str = "",
) -> LichessOpening | None:
    if not hits:
        return None
    if family_hint:
        hint = family_hint.strip().lower()
        fam_hits = [h for h in hits if h.name.lower().startswith(hint + ":")]
        if len(fam_hits) == 1:
            return fam_hits[0]
        if fam_hits:
            hits = fam_hits
    if eco:
        eco_u = eco.strip().upper()
        eco_hits = [h for h in hits if (h.eco or "").upper().startswith(eco_u[:3])]
        if len(eco_hits) == 1:
            return eco_hits[0]
        if eco_hits:
            hits = eco_hits
    if len(hits) != 1:
        return None
    return hits[0]


def lookup_lichess_fragment(
    fragment: str,
    *,
    eco: str = "",
    family_hint: str = "",
) -> LichessOpening | None:
    """
    Resolve a variation-only label to a full Lichess opening name.

  Never guesses when multiple catalog lines share the same variation name.
    """
    text = (fragment or "").strip()
    if not text:
        return None
    _, by_tail = _lichess_catalog()
    key = text.lower()
    hits = list(by_tail.get(key, []))
    if not hits:
        suffix = f": {text}".lower()
        by_name, _ = _lichess_catalog()
        hits = [
            row
            for name_lower, row in by_name.items()
            if name_lower.endswith(suffix)
        ]
    return _pick_lichess_match(hits, eco=eco, family_hint=family_hint)


def lookup_lichess_name(name: str) -> LichessOpening | None:
    by_name, _ = _lichess_catalog()
    return by_name.get(normalize_opening_name(name).lower())


def lookup_lichess_by_uci(uci: str | None) -> LichessOpening | None:
    """Exact catalog row for a lichess-openings UCI key (stable line identity)."""
    from chessapp.analysis.services.opening.opening_tree import get_lichess_opening_index

    key = (uci or "").strip()
    if not key:
        return None
    idx = get_lichess_opening_index()
    if idx is None:
        return None
    return idx.get_by_uci(key)


def _record_from_catalog(hit: LichessOpening, source: str) -> dict[str, Any]:
    """Build a canonical opening record from an authoritative catalog row."""
    name = (hit.name or "").strip()
    eco = (hit.eco or "").strip()
    family, variation_tail = split_lichess_name(name)
    if not family:
        return _unresolved_record(name or "Unknown", eco, source)

    full_name = name if variation_tail else family
    if variation_tail and not full_name.startswith(f"{family}:"):
        full_name = f"{family}: {variation_tail}"

    path = path_without_redundant_short(parse_opening_hierarchy(full_name))
    if not path:
        path = [family] if not variation_tail else [family, full_name]

    is_main = not variation_tail or full_name == family
    leaf_key = family if is_main else full_name
    variation_label: str | None = None
    if variation_tail and not is_main:
        variation_label = variation_tail.split(",")[0].strip()

    return {
        "name": full_name,
        "eco": eco,
        "family": family,
        "variation": variation_tail,
        "variation_label": variation_label,
        "path": path,
        "depth": len(path),
        "leaf_key": leaf_key,
        "leaf": full_name,
        "root": family,
        "catalog_uci": (hit.uci or "").strip() or None,
        "resolved": True,
        "source": source,
    }


def _snap_record_to_catalog(record: dict[str, Any]) -> dict[str, Any]:
    """Prefer catalog spelling/identity when the line exists in lichess-openings."""
    uci = (record.get("catalog_uci") or "").strip()
    if uci:
        hit = lookup_lichess_by_uci(uci)
        if hit:
            merged = _record_from_catalog(hit, str(record.get("source") or "catalog_uci"))
            return merged

    name = (record.get("name") or "").strip()
    if name:
        hit = lookup_lichess_name(name)
        if hit:
            return _record_from_catalog(hit, str(record.get("source") or "lichess_name"))
    return record


def finalize_opening_insight(
    opening: dict[str, Any],
    *,
    pgn_name: str | None = None,
    positions: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """
    Single exit point for persisted opening labels.

    Merges classifier output through resolve_opening_identity and snaps to the
    lichess-openings catalog so the same line always gets the same name/eco/path.
    """
    canon = resolve_opening_identity(
        name=opening.get("name"),
        eco=opening.get("eco"),
        pgn_name=pgn_name,
        positions=positions,
        catalog_uci=opening.get("catalog_uci"),
    )
    out = dict(opening)
    out["name"] = canon["name"]
    out["eco"] = canon["eco"]
    out["hierarchy_path"] = canon["path"]
    if canon.get("catalog_uci"):
        out["catalog_uci"] = canon["catalog_uci"]
    src = opening.get("classification_source") or canon.get("source")
    if src:
        out["classification_source"] = src
    return out


def _qualified_name_for_fragment(
    candidates: list[tuple[str, str, str]],
    fragment: str,
) -> str | None:
    """Find a Family: Variation candidate that contains this fragment."""
    frag = fragment.strip().lower()
    qualified = [
        name
        for _src, name, _eco in candidates
        if ":" in name and frag in name.lower() and is_opening_family(name.split(":", 1)[0].strip())
    ]
    if not qualified:
        return None
    return max(qualified, key=lambda n: (len(n), n))


def _canonical_is_trusted(canon: dict[str, Any]) -> bool:
    family = (canon.get("family") or "").strip()
    if not family or family in (UNRESOLVED_FAMILY, UNCLASSIFIED_FAMILY):
        return False
    if not is_opening_family(family):
        return False
    if is_variation_fragment(family):
        return False
    name = (canon.get("name") or "").strip()
    if name and is_variation_fragment(name) and ":" not in name:
        return False
    return canon.get("resolved") is not False


def lookup_lichess_eco(eco: str) -> LichessOpening | None:
    eco_u = (eco or "").strip().upper()
    if not eco_u:
        return None
    by_name, _ = _lichess_catalog()
    hits = [row for row in by_name.values() if (row.eco or "").upper().startswith(eco_u[:3])]
    return _pick_lichess_match(hits, eco=eco_u)


def _best_candidate(
    candidates: list[tuple[str, str, str]],
) -> tuple[str, str, str] | None:
    """Prefer qualified Lichess names (Family: Variation) over fragments."""
    if not candidates:
        return None

    def score(item: tuple[str, str, str]) -> tuple[int, int, int, str]:
        _src, name, _eco = item
        family, _ = split_lichess_name(name)
        qualified = 1 if family and is_opening_family(family) else 0
        family_only = 1 if is_opening_family(name) else 0
        return (qualified, family_only, len(name), name)

    return max(candidates, key=score)


def resolve_opening_identity(
    *,
    name: str | None = None,
    eco: str | None = None,
    pgn_name: str | None = None,
    positions: list[dict[str, Any]] | None = None,
    catalog_uci: str | None = None,
) -> dict[str, Any]:
    """
    Resolve one game to a canonical opening record.

    Priority: catalog_uci > position tree > qualified metadata > Lichess catalog > unresolved.
    """
    uci_key = (catalog_uci or "").strip()
    if uci_key:
        hit = lookup_lichess_by_uci(uci_key)
        if hit:
            return _record_from_catalog(hit, "catalog_uci")

    candidates: list[tuple[str, str, str]] = []
    eco_code = (eco or "").strip()

    if positions:
        try:
            from chessapp.analysis.services.opening.opening_tree import classify_opening_from_tree

            tree = classify_opening_from_tree(positions, pgn_opening_name=pgn_name)
            tree_name = normalize_opening_name(tree.get("name") or "")
            if tree_name:
                candidates.append(
                    ("position_tree", tree_name, (tree.get("eco") or eco_code or "").strip())
                )
            tree_uci = (tree.get("catalog_uci") or "").strip()
            if tree_uci:
                hit = lookup_lichess_by_uci(tree_uci)
                if hit:
                    return _record_from_catalog(hit, "position_tree")
        except Exception:
            pass

    for src, raw in (("pgn", pgn_name), ("metadata", name)):
        normalized = normalize_opening_name(raw or "")
        if normalized:
            candidates.append((src, normalized, eco_code))

    picked = _best_candidate(candidates)
    resolved_name = ""
    resolved_eco = eco_code
    source = "unresolved"

    if picked:
        source, resolved_name, resolved_eco = picked
        if not resolved_eco and picked[2]:
            resolved_eco = picked[2]

    if not resolved_name and candidates:
        _, resolved_name, resolved_eco = candidates[0]

    if resolved_name:
        exact = lookup_lichess_name(resolved_name)
        if exact:
            resolved_name = exact.name
            resolved_eco = resolved_eco or exact.eco
            source = f"lichess_{source}"

    family, variation_tail = split_lichess_name(resolved_name)

    if not family and resolved_name:
        if is_variation_fragment(resolved_name):
            qualified = _qualified_name_for_fragment(candidates, resolved_name)
            if qualified:
                resolved_name = qualified
                family, variation_tail = split_lichess_name(resolved_name)
                source = "pgn_qualified"
            else:
                family_hint = ""
                for _src, name, _eco in candidates:
                    if ":" in name:
                        family_hint = name.split(":", 1)[0].strip()
                        break
                hit = None
                if family_hint or resolved_eco:
                    hit = lookup_lichess_fragment(
                        resolved_name,
                        eco=resolved_eco,
                        family_hint=family_hint,
                    )
                if hit:
                    resolved_name = hit.name
                    resolved_eco = resolved_eco or hit.eco
                    family, variation_tail = split_lichess_name(resolved_name)
                    source = "lichess_fragment"
                elif resolved_eco:
                    hit = lookup_lichess_eco(resolved_eco)
                    if hit:
                        fam, _ = split_lichess_name(hit.name)
                        if fam:
                            resolved_name = f"{fam}: {resolved_name}"
                            family, variation_tail = split_lichess_name(resolved_name)
                            source = "eco_qualified"

    if not family and resolved_name and is_opening_family(resolved_name):
        family = resolved_name
        variation_tail = None

    if not family:
        return _unresolved_record(resolved_name or "Unknown", resolved_eco, source)

    full_name = resolved_name if variation_tail else family
    if variation_tail and not full_name.startswith(f"{family}:"):
        full_name = f"{family}: {variation_tail}"

    path = path_without_redundant_short(parse_opening_hierarchy(full_name))
    if not path:
        path = [family] if not variation_tail else [family, full_name]

    is_main = not variation_tail or full_name == family
    leaf_key = family if is_main else full_name
    variation_label: str | None = None
    if variation_tail and not is_main:
        variation_label = variation_tail.split(",")[0].strip()

    record = {
        "name": full_name,
        "eco": resolved_eco,
        "family": family,
        "variation": variation_tail,
        "variation_label": variation_label,
        "path": path,
        "depth": len(path),
        "leaf_key": leaf_key,
        "leaf": full_name,
        "root": family,
        "resolved": True,
        "source": source,
    }
    return _snap_record_to_catalog(record)


def _unresolved_record(name: str, eco: str, source: str) -> dict[str, Any]:
    return {
        "name": name,
        "eco": eco,
        "family": UNRESOLVED_FAMILY,
        "variation": name,
        "variation_label": name,
        "path": [],
        "depth": 0,
        "leaf_key": UNRESOLVED_FAMILY,
        "leaf": name,
        "root": UNRESOLVED_FAMILY,
        "resolved": False,
        "source": source,
    }


def ensure_canonical_opening(
    snap: dict[str, Any],
    game: Any | None = None,
    *,
    positions: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Return canonical_opening, upgrading legacy snapshots on read when needed."""
    canon = snap.get("canonical_opening") or {}
    if _canonical_is_trusted(canon):
        return canon

    pgn = None
    if game is not None:
        pgn = getattr(game, "opening_name", None)

    return resolve_opening_identity(
        name=canon.get("name") or snap.get("classified_opening"),
        eco=canon.get("eco") or snap.get("eco"),
        pgn_name=pgn,
        positions=positions,
    )


def opening_tree_keys(
    snap: dict[str, Any],
    game: Any | None = None,
) -> tuple[str, str]:
    """Return (family, leaf_key) aggregation keys for opening tree stats."""
    canon = ensure_canonical_opening(snap, game)
    family = (canon.get("family") or UNRESOLVED_FAMILY).strip()
    leaf_key = (canon.get("leaf_key") or canon.get("leaf") or family).strip()

    if family == UNRESOLVED_FAMILY:
        return UNCLASSIFIED_FAMILY, UNRESOLVED_FAMILY
    if leaf_key in (family, MAIN_LINE_KEY) or not canon.get("variation"):
        return family, family
    return family, leaf_key


def variation_label_for_display(family: str, leaf_key: str) -> str | None:
    """Short variation label for UI (without repeating the family name)."""
    if leaf_key in (family, MAIN_LINE_KEY):
        return "Main line"
    if leaf_key in (UNRESOLVED_FAMILY, "__other__", "__other_variations__"):
        return None
    prefix = f"{family}: "
    if leaf_key.startswith(prefix):
        tail = leaf_key[len(prefix) :]
        return tail.split(",")[0].strip()
    return leaf_key
