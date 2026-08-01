from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

from .body import extract_title, extract_transpositions, is_index_page
from .eco import parse_eco_prefix
from .models import TheoryLine, VariationRecord
from .moves import apply_moves_to_board, sanitize_move_line

_NS = {"mw": "http://www.mediawiki.org/xml/export-0.11/"}

TITLE_PREFIX = "Chess Opening Theory/"

MOVE_SEGMENT_RE = re.compile(r"^\d+\.\.\.[^/]+$|^\d+\.[^/]+$", re.I)
ECO_TOKEN_RE = re.compile(r"\b([A-E]\d{2})\b")
REDIRECT_LINE_RE = re.compile(r"^\s*#redirect\s*\[\[(.+?)\]\]\s*$", re.I)
THEORY_TABLE_START_RE = re.compile(r"\{\{\s*Chess/theory table\b", re.I)


def _strip_templates(text: str) -> str:
    # Very small wikitext cleaner. Not perfect, but good enough for prose extraction.
    text = re.sub(r"<ref[^>]*>.*?</ref>", "", text, flags=re.I | re.S)
    text = re.sub(r"</?blockquote[^>]*>", "", text, flags=re.I)
    text = re.sub(r"<[^>]+>", "", text)
    # Replace wiki links [[target|label]] -> label, [[target]] -> target
    text = re.sub(r"\[\[([^|\]]+)\|([^\]]+)\]\]", r"\2", text)
    text = re.sub(r"\[\[([^\]]+)\]\]", r"\1", text)
    # Remove remaining templates (non-nested approximation).
    text = re.sub(r"\{\{[^{}]{0,800}\}\}", "", text)
    # Remove tables quickly.
    text = re.sub(r"\{\|[\s\S]*?\|\}", "", text)
    # Headings == X == -> X
    text = re.sub(r"^={2,}\s*(.*?)\s*={2,}\s*$", r"\1", text, flags=re.M)
    text = re.sub(r"^\*+\s*", "", text, flags=re.M)
    text = re.sub(r"^:+\s*", "", text, flags=re.M)
    text = re.sub(r"\s+\n", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _moves_from_title(title: str) -> str | None:
    if not title.startswith(TITLE_PREFIX):
        return None
    segs = title[len(TITLE_PREFIX) :].split("/")
    moves = [s.strip() for s in segs if MOVE_SEGMENT_RE.match(s.strip())]
    if not moves:
        return None
    cand = " ".join(moves)
    return sanitize_move_line(cand) or cand


def _extract_braced_template(text: str, start: int) -> tuple[str, int] | None:
    """
    Extract a {{...}} template starting at `start` (which must point at '{{').
    Returns (template_text, end_index_exclusive).
    """
    if start < 0 or start + 1 >= len(text) or text[start : start + 2] != "{{":
        return None
    i = start
    depth = 0
    while i < len(text) - 1:
        two = text[i : i + 2]
        if two == "{{":
            depth += 1
            i += 2
            continue
        if two == "}}":
            depth -= 1
            i += 2
            if depth == 0:
                return text[start:i], i
            continue
        i += 1
    return None


def _parse_template_params(template_text: str) -> dict[str, str]:
    """
    Parse a template's pipe-delimited params into a dict.
    Very lightweight and assumes no nested '|' usage in values (good enough for Wikibooks theory tables).
    """
    inner = template_text.strip()
    if inner.startswith("{{"):
        inner = inner[2:]
    if inner.endswith("}}"):
        inner = inner[:-2]
    parts = inner.split("|")
    # parts[0] is the template name
    params: dict[str, str] = {}
    for part in parts[1:]:
        if "=" not in part:
            continue
        k, v = part.split("=", 1)
        key = k.strip()
        val = v.strip()
        if key:
            params[key] = val
    return params


def extract_theory_lines_from_wikitext(raw: str) -> list[TheoryLine]:
    lines: list[TheoryLine] = []
    if not raw:
        return lines
    i = 0
    while True:
        m = THEORY_TABLE_START_RE.search(raw, i)
        if not m:
            break
        tpl = _extract_braced_template(raw, m.start())
        if not tpl:
            i = m.end()
            continue
        tpl_text, end = tpl
        params = _parse_template_params(tpl_text)
        # Theories can be encoded as line1/line2... with optional nameN/evalN.
        for n in range(1, 250):
            line_key = f"line{n}"
            if line_key not in params:
                continue
            raw_line = params.get(line_key, "").strip()
            if not raw_line or raw_line == ".":
                continue
            name = (params.get(f"name{n}") or "").strip() or None
            ev = (params.get(f"eval{n}") or "").strip() or None
            # Clean wikitext emphasis/links a bit.
            raw_line = re.sub(r"''+", "", raw_line)
            raw_line = re.sub(r"\[\[([^|\]]+)\|([^\]]+)\]\]", r"\2", raw_line)
            raw_line = re.sub(r"\[\[([^\]]+)\]\]", r"\1", raw_line)
            raw_line = re.sub(r"<[^>]+>", "", raw_line).strip()
            lines.append(TheoryLine(name=name, moves_san=raw_line or None, eval=ev))
        i = end
    # Deduplicate identical (name, moves) pairs while keeping order.
    seen: set[tuple[str | None, str | None, str | None]] = set()
    out: list[TheoryLine] = []
    for ln in lines:
        key = (ln.name, ln.moves_san, ln.eval)
        if key in seen:
            continue
        seen.add(key)
        out.append(ln)
    return out


def _eco_from_wikitext(text: str) -> tuple[str | None, list[str]]:
    # Try to find ECO codes/ranges mentioned in templates.
    # We only reliably grab explicit codes; ranges are left as raw when ambiguous.
    codes = ECO_TOKEN_RE.findall(text or "")
    if not codes:
        return None, []
    seen: set[str] = set()
    uniq: list[str] = []
    for c in codes:
        if c not in seen:
            seen.add(c)
            uniq.append(c)
    return ("UNKNOWN", uniq)


@dataclass
class XmlPage:
    title: str
    text: str


def iter_opening_theory_pages(xml_path: Path) -> Iterable[XmlPage]:
    # Streaming parse: yields pages (title + text) for ns=0.
    ctx = ET.iterparse(str(xml_path), events=("end",))
    for ev, el in ctx:
        if el.tag.endswith("page"):
            title_el = el.find("mw:title", _NS)
            ns_el = el.find("mw:ns", _NS)
            text_el = el.find(".//mw:text", _NS)
            title = title_el.text if title_el is not None else ""
            ns = ns_el.text if ns_el is not None else ""
            text = text_el.text if text_el is not None and text_el.text else ""
            if ns == "0" and title.startswith(TITLE_PREFIX):
                yield XmlPage(title=title, text=text)
            el.clear()


def parse_xml_page(page: XmlPage, *, source_file: str) -> VariationRecord:
    title = page.title
    raw = page.text or ""
    theory_lines = extract_theory_lines_from_wikitext(raw)
    cleaned = _strip_templates(raw)

    # ID is the full title path (stable, includes hierarchy).
    rec_id = title
    name = title.split("/")[-1].strip() or title

    # Redirect detection (must happen before we trust moves from the title path).
    redirect_to = None
    first_line = (raw.splitlines()[0] if raw else "").strip()
    m_redir = REDIRECT_LINE_RE.match(first_line)
    if m_redir:
        redirect_to = m_redir.group(1).strip()

    moves_san = _moves_from_title(title) if not redirect_to else None
    moves_uci, fen, move_count, moves_ok = apply_moves_to_board(moves_san or "")

    eco_range_raw, eco_codes = _eco_from_wikitext(raw)
    if eco_range_raw and eco_range_raw != "UNKNOWN":
        eco_range_raw, eco_codes = parse_eco_prefix(eco_range_raw)

    prose = cleaned
    page_type = "leaf"
    if redirect_to:
        page_type = "redirect"
    if is_index_page(name, cleaned):
        page_type = "index"
    elif len(prose) > 3500 or (not moves_san and len(prose) > 1400):
        page_type = "hub"

    exclude = page_type in ("index", "redirect")

    return VariationRecord(
        id=rec_id,
        source_file=source_file,
        eco_range_raw=eco_range_raw,
        eco_codes=eco_codes,
        name=name,
        title=extract_title(prose, name),
        moves_san=moves_san,
        moves_uci=moves_uci,
        fen=fen,
        move_count=move_count,
        moves_parse_ok=moves_ok,
        prose=prose,
        lines=theory_lines,
        transpositions=extract_transpositions(prose),
        page_type=page_type,
        redirect_to=redirect_to,
        exclude_from_rag=exclude,
        search_text="",  # caller fills after Lichess join if desired
        lichess_name=None,
        lichess_eco=None,
        lichess_pgn=None,
    )

