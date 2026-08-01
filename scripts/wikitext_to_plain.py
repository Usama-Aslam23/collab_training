#!/usr/bin/env python3
"""Convert Wikibooks chess opening wikitext to readable plain text."""

from __future__ import annotations

import argparse
import html
import re
from pathlib import Path

REF_RE = re.compile(r"<ref\b[^>]*>.*?</ref>", re.DOTALL | re.IGNORECASE)
REF_SELF_RE = re.compile(r"<ref\b[^/>]*/>", re.IGNORECASE)
HTML_COMMENT_RE = re.compile(r"<!--.*?-->", re.DOTALL)
NOWIKI_RE = re.compile(r"<nowiki>.*?</nowiki>", re.DOTALL | re.IGNORECASE)
TABLE_RE = re.compile(r"<table\b[^>]*>.*?</table>", re.DOTALL | re.IGNORECASE)
HTML_TAG_RE = re.compile(r"<[^>]+>")
HEADING_RE = re.compile(r"^(={1,6})\s*(.+?)\s*\1\s*$", re.MULTILINE)
EXTERNAL_LINK_RE = re.compile(r"\[((?:https?:)?//[^\]\s|]+)(?:\s+([^\]]+))?\]")
FILE_LINK_RE = re.compile(r"\[\[(?:File|Image|Media):[^\]]+\]\]", re.IGNORECASE)
WIKI_LINK_RE = re.compile(r"\[\[([^|\]]+)(?:\|([^\]]+))?\]\]")
BOLD_RE = re.compile(r"'''(.+?)'''")
ITALIC_RE = re.compile(r"''(.+?)''")
BULLET_RE = re.compile(r"^[\#\*;:]+", re.MULTILINE)
HR_RE = re.compile(r"^-{4,}\s*$", re.MULTILINE)
CATEGORY_RE = re.compile(r"\[\[(?:Category|Wikibooks):[^\]]+\]\]", re.IGNORECASE)


def remove_all_templates(text: str) -> str:
    """Remove {{...}} templates without crossing unclosed tags into later }}."""
    previous = None
    while previous != text:
        previous = text
        text = re.sub(r"\{\{[^{}]*?\}\}", "", text, flags=re.DOTALL)
        text = re.sub(r"\{\{.*?\}\}", "", text, flags=re.DOTALL)
    # Unclosed template lines (e.g. board diagrams missing closing braces).
    text = re.sub(r"^\{\{.*$", "", text, flags=re.MULTILINE)
    return text


def strip_html_fragment(fragment: str) -> str:
    fragment = html.unescape(fragment)
    fragment = REF_RE.sub("", fragment)
    fragment = REF_SELF_RE.sub("", fragment)
    fragment = fragment.replace("<br>", "\n").replace("<br/>", "\n").replace("<br />", "\n")
    fragment = HTML_TAG_RE.sub("", fragment)
    fragment = re.sub(r"[ \t]+\n", "\n", fragment)
    return fragment.strip()


def table_to_text(table_html: str) -> str:
    rows: list[str] = []
    for row_match in re.finditer(r"<tr\b[^>]*>(.*?)</tr>", table_html, re.DOTALL | re.IGNORECASE):
        cells: list[str] = []
        for cell_match in re.finditer(
            r"<t[hd]\b[^>]*>(.*?)</t[hd]>",
            row_match.group(1),
            re.DOTALL | re.IGNORECASE,
        ):
            cell = strip_html_fragment(cell_match.group(1))
            cell = WIKI_LINK_RE.sub(
                lambda match: match.group(2) or link_label(match.group(1)),
                cell,
            )
            cell = re.sub(r"\s+", " ", cell).strip()
            if cell:
                cells.append(cell)
        if cells:
            rows.append(" | ".join(cells))
    return "\n".join(rows)


def link_label(target: str) -> str:
    target = target.strip()
    if target.startswith("/"):
        return target.rsplit("/", 1)[-1]
    if "/" in target:
        return target.rsplit("/", 1)[-1]
    return target.replace("_", " ")


def convert_tables(text: str) -> str:
    def replace_table(match: re.Match[str]) -> str:
        converted = table_to_text(match.group(0))
        return f"\n{converted}\n" if converted else ""

    return TABLE_RE.sub(replace_table, text)


def convert_headings(text: str) -> str:
    def replace_heading(match: re.Match[str]) -> str:
        title = match.group(2).strip()
        return f"\n\n{title}\n\n"

    return HEADING_RE.sub(replace_heading, text)


def convert_links(text: str) -> str:
    text = FILE_LINK_RE.sub("", text)
    text = EXTERNAL_LINK_RE.sub(
        lambda match: (match.group(2) or match.group(1)).strip(),
        text,
    )
    text = WIKI_LINK_RE.sub(
        lambda match: (match.group(2) or link_label(match.group(1))).strip(),
        text,
    )
    return text


def convert_emphasis(text: str) -> str:
    text = BOLD_RE.sub(r"\1", text)
    text = ITALIC_RE.sub(r"\1", text)
    return text


def convert_lists(text: str) -> str:
    lines: list[str] = []
    for line in text.splitlines():
        stripped = BULLET_RE.sub("", line)
        if stripped != line and stripped.strip():
            lines.append(f"- {stripped.lstrip()}")
        else:
            lines.append(line)
    return "\n".join(lines)


def drop_empty_tail_sections(text: str) -> str:
    """Remove boilerplate tail sections that are empty after template stripping."""
    for section in ("References", "See also", "External links"):
        pattern = re.compile(
            rf"\n\n{re.escape(section)}\n\n[\s\S]*\Z",
            re.IGNORECASE,
        )
        text = pattern.sub("", text)
    return text


def normalize_whitespace(text: str) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"\n{3,}", "\n\n", text)
    text = re.sub(r"[ \t]+\n", "\n", text)
    text = drop_empty_tail_sections(text)
    return text.strip() + "\n"


def wikitext_to_plain(text: str) -> str:
    text = html.unescape(text)
    text = HTML_COMMENT_RE.sub("", text)
    text = NOWIKI_RE.sub("", text)
    text = convert_tables(text)
    text = REF_RE.sub("", text)
    text = REF_SELF_RE.sub("", text)
    text = remove_all_templates(text)

    # Strip remaining HTML
    text = text.replace("<blockquote>", "\n").replace("</blockquote>", "\n")
    text = text.replace("<p>", "").replace("</p>", "\n")
    text = HTML_TAG_RE.sub("", text)

    text = convert_headings(text)
    text = convert_links(text)
    text = convert_emphasis(text)
    text = CATEGORY_RE.sub("", text)
    text = HR_RE.sub("", text)
    text = convert_lists(text)

    # Leftover wiki artifacts
    text = text.replace("<<!--", "").replace("-->>", "")
    text = re.sub(r"`+", "", text)
    text = convert_links(text)
    text = re.sub(r"^\|\s*", "", text, flags=re.MULTILINE)
    text = re.sub(r"\s*\|\s*$", "", text, flags=re.MULTILINE)
    return normalize_whitespace(text)


def convert_file(path: Path) -> None:
    path.write_text(wikitext_to_plain(path.read_text(encoding="utf-8")), encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "directory",
        type=Path,
        nargs="?",
        default=Path("opening-theory/pages"),
    )
    args = parser.parse_args()

    files = sorted(args.directory.glob("*.txt"))
    if not files:
        raise SystemExit(f"No .txt files in {args.directory}")

    for path in files:
        convert_file(path)

    print(f"Converted {len(files)} files in {args.directory}")


if __name__ == "__main__":
    main()
