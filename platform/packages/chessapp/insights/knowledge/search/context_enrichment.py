"""Parent-line and transposition context for thin opening-theory hits."""

from __future__ import annotations

import re
from typing import Any

ROOT_NODE_ID = "Chess Opening Theory"

# Records below these thresholds may pull prose/lines from ancestors.
THIN_PROSE_CHARS = 520
THIN_LINE_COUNT = 2


def last_move_label_from_text(moves_text: str, applied_san: list[str]) -> str | None:
    """E.g. applied 'd4' + text '... 4. d4' -> '4. d4'."""
    if not applied_san:
        return None
    last = applied_san[-1]
    label: str | None = None
    for m in re.finditer(
        rf"(\d+)\.\s*(?:\.\.\.\s*)?{re.escape(last)}\b",
        moves_text,
        re.I,
    ):
        label = f"{m.group(1)}. {last}"
    return label or last


def node_parent_id(node_id: str) -> str | None:
    if "/" not in node_id:
        return None
    head, _, _tail = node_id.rpartition("/")
    return head or None


def record_is_thin(record: dict[str, Any]) -> bool:
    prose = (record.get("prose") or "").strip()
    lines = record.get("lines") or []
    substantive_lines = sum(
        1
        for ln in lines
        if isinstance(ln, dict) and (ln.get("moves_san") or "").strip()
    )
    if substantive_lines >= THIN_LINE_COUNT:
        return False
    if len(prose) >= THIN_PROSE_CHARS and substantive_lines >= 1:
        return False
    return len(prose) < THIN_PROSE_CHARS


def _format_theory_lines(lines: list[Any], *, limit: int = 4) -> list[str]:
    out: list[str] = []
    for ln in lines[:limit]:
        if not isinstance(ln, dict):
            continue
        mv = (ln.get("moves_san") or "").strip()
        if not mv:
            continue
        label = ln.get("name") or "Line"
        ev = (ln.get("eval") or "").strip()
        out.append(f"- {label}: {mv} {ev}".strip())
    return out


def build_parent_context(
    record: dict[str, Any],
    by_id: dict[str, dict[str, Any]],
    *,
    max_ancestors: int = 2,
    max_prose_chars: int = 700,
) -> str | None:
    """Walk up the title path and collect prose + theory lines from ancestors."""
    if not record_is_thin(record):
        return None

    own_prose = (record.get("prose") or "").strip()
    own_line_keys = {
        (ln.get("moves_san") or "").strip().lower()
        for ln in (record.get("lines") or [])
        if isinstance(ln, dict)
    }

    blocks: list[str] = []
    current_id = node_parent_id(record["id"])
    depth = 0

    while current_id and depth < max_ancestors:
        if current_id == ROOT_NODE_ID:
            break
        parent = by_id.get(current_id)
        if not parent:
            break

        display = parent.get("title") or parent.get("name") or current_id
        section: list[str] = [f"#### Parent: {display}"]
        if parent.get("moves_san"):
            section.append(f"Line: {parent['moves_san']}")

        prose = (parent.get("prose") or "").strip()
        if prose and prose != own_prose:
            section.append(prose[:max_prose_chars])

        parent_lines = _format_theory_lines(parent.get("lines") or [])
        new_lines = [
            ln
            for ln in parent_lines
            if ln.split(":", 1)[-1].strip().lower() not in own_line_keys
        ]
        if new_lines:
            section.append("Theory lines from parent:")
            section.extend(new_lines[:4])

        if len(section) > 1:
            blocks.append("\n\n".join(section))

        current_id = node_parent_id(current_id)
        depth += 1

    if not blocks:
        return None
    return "Parent context (earlier moves in this line):\n\n" + "\n\n".join(blocks)


def transposition_peers(
    node_id: str,
    fen_key_value: str | None,
    by_fen_key: dict[str, list[dict[str, Any]]],
    *,
    limit: int = 5,
) -> list[dict[str, str]]:
    if not fen_key_value:
        return []
    peers = by_fen_key.get(fen_key_value) or []
    if len(peers) < 2:
        return []
    out: list[dict[str, str]] = []
    for rec in peers:
        rid = rec["id"]
        if rid == node_id:
            continue
        out.append(
            {
                "id": rid,
                "title": rec.get("title") or rec.get("name") or rid,
            }
        )
        if len(out) >= limit:
            break
    return out
