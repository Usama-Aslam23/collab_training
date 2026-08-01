"""
Classify games using the repo's complete opening tree (lichess-openings + theory_tree).

Data lives under ``opening-theory/`` at the repository root — not the user's course repertoire.
"""

from __future__ import annotations

import json
import logging
import re
from functools import lru_cache
from pathlib import Path
from typing import Any

from chessapp.analysis.core.config import settings
from chessapp.insights.knowledge.parser.lichess import LichessIndex, LichessOpening, load_lichess_openings
from chessapp.insights.opening_hierarchy import normalize_opening_name
from chessapp.insights.opening_identity import lookup_lichess_name

logger = logging.getLogger(__name__)

_TREE_EXIT_CLASS = "named_line"

# platform/packages/chessapp/analysis/services/opening/opening_tree.py → repo root
_REPO_ROOT = Path(__file__).resolve().parents[6]
_OPENING_THEORY = _REPO_ROOT / "opening-theory"


def _fen_key(fen: str | None) -> str | None:
    if not fen:
        return None
    parts = fen.split()
    if len(parts) < 4:
        return None
    return " ".join(parts[:4])


@lru_cache(maxsize=1)
def get_lichess_opening_index() -> LichessIndex | None:
    """Full ECO tree (~3.7k lines) from lichess-org/chess-openings."""
    vendor = _OPENING_THEORY / "vendor" / "lichess-openings"
    if not vendor.is_dir():
        logger.warning("opening tree vendor missing: %s", vendor)
        return None
    try:
        rows = load_lichess_openings(cache_dir=vendor, download=False)
    except OSError as e:
        logger.warning("could not load lichess-openings: %s", e)
        return None
    if not rows:
        return None
    logger.info("loaded lichess opening index (%s entries)", len(rows))
    return LichessIndex(rows)


@lru_cache(maxsize=1)
def get_lichess_opening_by_epd() -> dict[str, LichessOpening]:
    """Map EPD → deepest lichess opening at that position (handles transpositions)."""
    idx = get_lichess_opening_index()
    if idx is None:
        return {}
    vendor = _OPENING_THEORY / "vendor" / "lichess-openings"
    try:
        rows = load_lichess_openings(cache_dir=vendor, download=False)
    except OSError:
        return {}
    by_epd: dict[str, LichessOpening] = {}
    for row in rows:
        if not row.epd:
            continue
        prev = by_epd.get(row.epd)
        if prev is None or len(row.uci.split()) > len(prev.uci.split()):
            by_epd[row.epd] = row
    logger.info("loaded lichess EPD map (%s positions)", len(by_epd))
    return by_epd


def _opening_at_fen(fen: str | None, *, epd_index: dict[str, LichessOpening]) -> LichessOpening | None:
    if not fen or not epd_index:
        return None
    try:
        import chess

        return epd_index.get(chess.Board(fen).epd())
    except (ValueError, ImportError):
        return None


@lru_cache(maxsize=1)
def get_theory_nodes_by_fen() -> dict[str, dict[str, Any]]:
    """Deepest wiki theory node per normalized FEN (from theory_tree.jsonl)."""
    path = _OPENING_THEORY / "index" / "theory_tree.jsonl"
    if not path.is_file():
        return {}
    by_fen: dict[str, dict[str, Any]] = {}
    with path.open(encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                node = json.loads(line)
            except json.JSONDecodeError:
                continue
            fk = node.get("fen_key") or _fen_key(node.get("fen"))
            if not fk:
                continue
            prev = by_fen.get(fk)
            if prev is None or int(node.get("depth") or 0) > int(prev.get("depth") or 0):
                by_fen[fk] = node
    logger.info("loaded theory FEN map (%s positions)", len(by_fen))
    return by_fen


def _label_from_lichess(hit: LichessOpening) -> tuple[str, str]:
    return (hit.name or "").strip(), (hit.eco or "").strip()


# Bare move segments like "6. Be2" or "6...e5" — theory node names, not opening names.
_MOVE_SEGMENT_RE = re.compile(r"^\d+\s*\.")
_OPENING_NAME_MAX_LEN = 80


def _looks_like_opening_name(label: str) -> bool:
    """Reject prose descriptions and bare move segments masquerading as opening names.

    Real opening names stay short and never end with a sentence period, but may contain
    abbreviations like "St. Petersburg" — so length and a trailing period are the signals,
    not the mere presence of ". ".
    """
    text = (label or "").strip()
    if not text or text.startswith("__"):
        return False
    if len(text) > _OPENING_NAME_MAX_LEN:
        return False
    if text.endswith("."):
        return False
    if _MOVE_SEGMENT_RE.match(text):
        return False
    return True


def _label_from_theory(node: dict[str, Any]) -> tuple[str, str]:
    title = (node.get("title") or "").strip()
    name = (node.get("name") or "").strip()
    if _looks_like_opening_name(title):
        label = title
    elif _looks_like_opening_name(name):
        label = name
    else:
        label = ""
    eco_codes = node.get("eco_codes") or []
    eco = str(eco_codes[0]).strip() if eco_codes else ""
    return label, eco


def _pgn_name_preferred(pgn_name: str, tree_name: str) -> bool:
    """Use provider PGN label when it names a deeper catalog line than our tree match."""
    pgn = normalize_opening_name(pgn_name or "")
    tree = normalize_opening_name(tree_name or "")
    if not pgn:
        return False
    if not tree:
        return True
    pgn_hit = lookup_lichess_name(pgn)
    tree_hit = lookup_lichess_name(tree)
    if pgn_hit and tree_hit:
        pgn_depth = len(pgn_hit.uci.split())
        tree_depth = len(tree_hit.uci.split())
        return pgn_depth > tree_depth
    if pgn_hit and not tree_hit:
        return True
    if len(pgn) > len(tree):
        return True
    pgn_l, tree_l = pgn.lower(), tree.lower()
    return tree_l in pgn_l and pgn_l != tree_l


def classify_opening_from_tree(
    positions: list[dict[str, Any]],
    *,
    pgn_opening_name: str | None = None,
) -> dict[str, Any]:
    """
    Match lichess-openings by UCI prefix and by EPD at each position (transpositions).

    The reported opening is the **last named line still matched** before book exit —
    e.g. 1.Nf3 c5 2.c4 transposes to English Symmetrical even though move order differs
    from ``1.c4 c5`` in the database.
    """
    from chessapp.analysis.services.game_insights.move_numbers import ply_to_move_number

    lichess_idx = get_lichess_opening_index()
    epd_index = get_lichess_opening_by_epd()
    theory_by_fen = get_theory_nodes_by_fen()

    last_opening: LichessOpening | None = None
    best_theory: dict[str, Any] | None = None
    best_theory_depth = -1
    uci_parts: list[str] = []
    book_exit_ply: int | None = None
    book_exit_san: str | None = None
    seen_book = False

    max_ply = settings.OPENING_MAX_PLY_NUMBER
    by_ply = {int(p.get("ply_number") or 0): p for p in positions}

    for ply in range(0, max_ply + 1):
        pos = by_ply.get(ply)
        if not pos:
            if ply > 0:
                break
            continue
        mv = (pos.get("move_uci") or "").strip()
        if ply > 0 and mv:
            uci_parts.append(mv)

        matched: LichessOpening | None = None

        if lichess_idx and uci_parts:
            hit = lichess_idx.match_longest_prefix(" ".join(uci_parts))
            if hit and len(hit.uci.split()) == len(uci_parts):
                matched = hit

        if matched is None:
            matched = _opening_at_fen(pos.get("fen"), epd_index=epd_index)

        if matched is not None:
            last_opening = matched
            seen_book = True
        elif seen_book and book_exit_ply is None and ply > 0:
            book_exit_ply = ply
            book_exit_san = (pos.get("move_san") or "").strip() or mv

        fk = _fen_key(pos.get("fen"))
        if fk and fk in theory_by_fen:
            node = theory_by_fen[fk]
            depth = int(node.get("depth") or 0)
            if depth >= best_theory_depth:
                best_theory = node
                best_theory_depth = depth

    name, eco = "", ""
    catalog_uci = ""
    classification_source = "opening_tree"
    if last_opening:
        name, eco = _label_from_lichess(last_opening)
        catalog_uci = (last_opening.uci or "").strip()
    if best_theory:
        t_name, t_eco = _label_from_theory(best_theory)
        # Prefer specific lichess variation name; use theory title when lichess is empty or generic.
        if t_name and (not name or len(t_name) > len(name)):
            name = t_name
        if t_eco and not eco:
            eco = t_eco

    if not name and pgn_opening_name:
        pgn_norm = normalize_opening_name(pgn_opening_name)
        pgn_hit = lookup_lichess_name(pgn_norm) if pgn_norm else None
        if pgn_hit:
            last_opening = pgn_hit
            name, eco = _label_from_lichess(pgn_hit)
            catalog_uci = (pgn_hit.uci or "").strip()
            classification_source = "pgn_metadata"
        else:
            name = pgn_norm or pgn_opening_name.strip()

    if pgn_opening_name and last_opening:
        pgn_norm = normalize_opening_name(pgn_opening_name)
        pgn_hit = lookup_lichess_name(pgn_norm) if pgn_norm else None
        if pgn_hit:
            tree_uci = (last_opening.uci or "").strip()
            pgn_uci = (pgn_hit.uci or "").strip()
            if pgn_uci == tree_uci:
                last_opening = pgn_hit
                name, eco = _label_from_lichess(pgn_hit)
                catalog_uci = pgn_uci
            elif len(pgn_uci.split()) > len(tree_uci.split()):
                last_opening = pgn_hit
                name, eco = _label_from_lichess(pgn_hit)
                catalog_uci = pgn_uci
                classification_source = "pgn_metadata"
        elif _pgn_name_preferred(pgn_opening_name, name):
            pgn_norm = normalize_opening_name(pgn_opening_name)
            if pgn_norm:
                name = pgn_norm
                classification_source = "pgn_metadata"

    line_san: list[str] = []
    for ply in range(1, max_ply + 1):
        pos = by_ply.get(ply)
        if not pos:
            break
        san = (pos.get("move_san") or "").strip()
        if san:
            line_san.append(san)

    from chessapp.insights.opening_hierarchy import parse_opening_hierarchy, path_without_redundant_short

    return {
        "name": name,
        "eco": eco,
        "hierarchy_path": path_without_redundant_short(parse_opening_hierarchy(name)),
        "catalog_uci": catalog_uci or None,
        "book_exit_move": ply_to_move_number(book_exit_ply) if book_exit_ply else None,
        "book_exit_san": book_exit_san,
        "book_exit_class": _TREE_EXIT_CLASS if book_exit_ply else None,
        "variation_line_san": line_san,
        "classification_source": classification_source,
    }
