from __future__ import annotations

import re

from .moves import normalize_move_line, parse_table_row, sanitize_move_line

THEORY_TABLE_RE = re.compile(r"^theory\s+table\s*$", re.I | re.MULTILINE)
REDIRECT_RE = re.compile(
    r"^-\s*(?:REDIRECT|redirect)\s+(.+?)\s*$",
    re.I | re.MULTILINE,
)
MOVE_LINE_RE = re.compile(
    r"^(\d+\.{1,3}\s*.+)$",
    re.MULTILINE,
)
TRANSPOSITION_RE = re.compile(
    r"\b(transpos(?:e|ing|es|ition)|as if (?:they )?had played)\b[^.\n]{0,120}",
    re.I,
)

INDEX_NAME_MARKERS = (
    "eco index",
    "introduction",
    "footer",
    "organization",
    "page names",
    "by following links",
    "pachinkoindex",
    "super theory table",
)


def is_index_page(name: str, body: str) -> bool:
    lower = name.lower()
    if any(marker in lower for marker in INDEX_NAME_MARKERS):
        return True
    if len(body.splitlines()) > 120 and "statistics" in body.lower():
        return True
    if "{|" in body or "QuickNavigation" in body:
        return True
    return False


def parse_redirect(body: str) -> str | None:
    match = REDIRECT_RE.search(body.strip())
    if not match:
        return None
    target = match.group(1).strip()
    target = re.sub(r"\s*·\s*.*$", "", target)
    return target or None


def split_prose_and_table(body: str) -> tuple[str, str]:
    match = THEORY_TABLE_RE.search(body)
    if not match:
        return body.strip(), ""
    return body[: match.start()].strip(), body[match.end() :].strip()


def extract_title(prose: str, fallback_name: str) -> str | None:
    for line in prose.splitlines():
        line = line.strip()
        if not line:
            continue
        if line.startswith("- "):
            continue
        if " · " in line:
            return line.split(" · ", 1)[-1].strip()
        return line
    return fallback_name or None


def find_main_move_line(table_section: str, prose: str) -> str | None:
    for line in table_section.splitlines():
        line = line.strip()
        if not line or line == ".":
            continue
        if MOVE_LINE_RE.match(line) and "|" not in line:
            cand = sanitize_move_line(line)
            if cand:
                return cand
    if not table_section.strip():
        for line in prose.splitlines():
            line = line.strip()
            if MOVE_LINE_RE.match(line):
                cand = sanitize_move_line(line)
                if cand:
                    return cand
    return None


def parse_theory_lines(table_section: str) -> list[tuple[str | None, str | None, str | None, str | None]]:
    lines: list[tuple[str | None, str | None, str | None, str | None]] = []
    for row in table_section.splitlines():
        row = row.strip()
        if not row or row == ".":
            continue
        if MOVE_LINE_RE.match(row) and "|" not in row:
            continue
        if re.match(r"^\d+\s*\|", row):
            continue
        parsed = parse_table_row(row)
        if parsed:
            lines.append(parsed)
    return lines


def extract_transpositions(prose: str) -> list[str]:
    found: list[str] = []
    for match in TRANSPOSITION_RE.finditer(prose):
        snippet = match.group(0).strip()
        if snippet and snippet not in found:
            found.append(snippet[:200])
    return found[:12]
