#!/usr/bin/env python3
"""Extract Wikibooks opening pages to one .txt file per page (ECO_opening name)."""

from __future__ import annotations

import argparse
import hashlib
import html
import re
from pathlib import Path

PREFIX = "Chess Opening Theory/"
PAGE_RE = re.compile(r"(?=\s*<page>)")
TITLE_RE = re.compile(r"<title>(.*?)</title>")
TEXT_RE = re.compile(r"<text[^>]*>(.*?)</text>", re.DOTALL)
ECO_LINE_RE = re.compile(r"^\|eco\s*=\s*([^\n]*)$", re.MULTILINE | re.IGNORECASE)
WIKI_ECO_RE = re.compile(r"\[\[[^\]]+\|([^\]]+)\]\]")
PARENT_RE = re.compile(
    r"\|parent\s*=\s*\[\[(?:\.\./)*([^\]|#]+)",
    re.IGNORECASE,
)
PARENT_REL_RE = re.compile(r"\|parent\s*=\s*\[\[\.\./\|", re.IGNORECASE)
POSITION_BLOCK_RE = re.compile(
    r"\{\{Chess Opening Theory/Position(.*?)\}\}",
    re.DOTALL,
)
HEADING_RE = re.compile(r"={1,2}\s*([^=\n]+?)\s*={1,2}")
INVALID_FS_CHARS_RE = re.compile(r'[<>:"/\\|?*]')
BOARD_ROW_RE = re.compile(r"^[rdpdplnlblqlkl|=\s]+$", re.IGNORECASE)


def split_pages(xml_text: str) -> list[str]:
    return [chunk for chunk in PAGE_RE.split(xml_text) if "<page>" in chunk]


def page_title(chunk: str) -> str:
    match = TITLE_RE.search(chunk)
    if not match:
        raise ValueError("Page chunk missing <title>")
    return match.group(1)


def page_wikitext(chunk: str) -> str:
    match = TEXT_RE.search(chunk)
    if not match:
        return ""
    return html.unescape(match.group(1))


def normalize_eco_token(token: str) -> str:
    token = token.replace("—", "-").replace("–", "-").strip()
    token = re.sub(r"\s+", "", token)
    return token


def is_valid_eco_code(code: str) -> bool:
    return bool(re.match(r"^[A-E]\d{2}(?:-[A-E]?\d{0,2})?$", code, re.I))


def parse_eco_codes(eco_line: str) -> list[str]:
    if not eco_line.strip():
        return []

    codes = [normalize_eco_token(m) for m in WIKI_ECO_RE.findall(eco_line)]
    if not codes:
        raw = normalize_eco_token(eco_line)
        if raw:
            codes = [raw]

    expanded: list[str] = []
    for code in codes:
        for part in re.split(r"\s+and\s+", code, flags=re.IGNORECASE):
            part = part.strip().strip(",")
            if part and is_valid_eco_code(part):
                expanded.append(part.upper())
    return expanded


def extract_eco_line(body: str) -> str:
    match = ECO_LINE_RE.search(body)
    return match.group(1).strip() if match else ""


def extract_parent_title(body: str, title: str) -> str | None:
    match = PARENT_RE.search(body)
    if match:
        parent = match.group(1).strip()
        if parent.startswith(PREFIX):
            return parent
        return PREFIX + parent.lstrip("/")

    if PARENT_REL_RE.search(body):
        rel = title[len(PREFIX) :].rsplit("/", 1)[0]
        return PREFIX + rel if rel else PREFIX.rstrip("/")

    return None


def opening_name_from_position(block: str) -> str | None:
    inline = re.match(r"\|=?([^|\n}]+)", block)
    if inline:
        candidate = inline.group(1).strip()
        if candidate and candidate != "=" and not BOARD_ROW_RE.match(candidate):
            return candidate

    for line in block.splitlines():
        pipe_name = re.match(r"^\|([^|=]+)\|\s*$", line.strip())
        if not pipe_name:
            continue
        candidate = pipe_name.group(1).strip()
        if candidate and not BOARD_ROW_RE.match(candidate):
            return candidate

    return None


def opening_name_from_heading(body: str) -> str | None:
    match = HEADING_RE.search(body)
    if not match:
        return None
    heading = match.group(1).strip()
    if " · " in heading:
        heading = heading.split(" · ", 1)[-1].strip()
    return heading or None


def is_valid_opening_name(name: str) -> bool:
    if not name or len(name) > 120:
        return False
    if any(token in name for token in ("[[", "]]", "{{", "}}", "|eco")):
        return False
    if re.search(r"\b(rd|pd|pl|nl|bl|ql|kl)\|", name, re.I):
        return False
    return True


def extract_opening_name(body: str, title: str) -> str:
    block_match = POSITION_BLOCK_RE.search(body)
    if block_match:
        name = opening_name_from_position(block_match.group(1))
        if name and is_valid_opening_name(name):
            return name

    name = opening_name_from_heading(body)
    if name and is_valid_opening_name(name):
        return name

    path = title[len(PREFIX) :] if title.startswith(PREFIX) else title
    return path.split("/")[-1] if path else title


def resolve_eco(
    title: str,
    pages: dict[str, str],
    cache: dict[str, list[str]],
    stack: set[str] | None = None,
) -> list[str]:
    if title in cache:
        return cache[title]

    if stack is None:
        stack = set()
    if title in stack:
        return []

    stack.add(title)
    body = pages.get(title, "")
    codes = parse_eco_codes(extract_eco_line(body))

    if not codes:
        parent = extract_parent_title(body, title)
        if parent and parent in pages:
            codes = resolve_eco(parent, pages, cache, stack)
        elif title.startswith(PREFIX):
            parts = title[len(PREFIX) :].split("/")
            for i in range(len(parts) - 1, 0, -1):
                ancestor = PREFIX + "/".join(parts[:i])
                if ancestor in pages:
                    codes = resolve_eco(ancestor, pages, cache, stack.copy())
                    if codes:
                        break

    cache[title] = codes
    return codes


def eco_slug(codes: list[str]) -> str:
    return "+".join(codes) if codes else "UNKNOWN"


def title_path_slug(title: str) -> str:
    path = title[len(PREFIX) :] if title.startswith(PREFIX) else title
    slug = path.replace("/", "_").replace(" ", "")
    slug = INVALID_FS_CHARS_RE.sub("", slug)
    return slug[:120]


def sanitize_filename(stem: str) -> str:
    stem = INVALID_FS_CHARS_RE.sub("", stem)
    stem = re.sub(r"\s+", " ", stem).strip().rstrip(".")
    return stem[:200] if len(stem) > 200 else stem


def unique_title_suffix(title: str) -> str:
    slug = title_path_slug(title)
    if slug:
        return slug
    return hashlib.sha1(title.encode("utf-8")).hexdigest()[:12]


def build_filename(
    eco: list[str],
    name: str,
    title: str,
    used_files: set[str],
) -> str:
    """Return a unique filename; used_files stores casefolded names for macOS."""

    def reserve(candidate: str) -> str | None:
        key = candidate.casefold()
        if key in used_files:
            return None
        used_files.add(key)
        return candidate

    base = sanitize_filename(f"{eco_slug(eco)}_{name}")
    candidate = f"{base}.txt"
    if reserved := reserve(candidate):
        return reserved

    suffix = unique_title_suffix(title)
    digest = hashlib.sha1(title.encode("utf-8")).hexdigest()[:10]
    candidate = f"{base}__{suffix}_{digest}.txt"
    if reserved := reserve(candidate):
        return reserved

    counter = 2
    while True:
        extra = hashlib.sha1(f"{title}:{counter}".encode("utf-8")).hexdigest()[:6]
        candidate = f"{base}__{suffix}_{digest}_{extra}.txt"
        if reserved := reserve(candidate):
            return reserved
        counter += 1


def extract_pages(xml_path: Path, output_dir: Path) -> dict[str, int]:
    xml_text = xml_path.read_text(encoding="utf-8")
    chunks = split_pages(xml_text)

    pages: dict[str, str] = {}
    for chunk in chunks:
        title = page_title(chunk)
        if not title.startswith(PREFIX):
            continue
        pages[title] = page_wikitext(chunk)

    eco_cache: dict[str, list[str]] = {}
    used_files: set[str] = set()
    stats = {"pages": 0, "with_eco": 0, "unknown_eco": 0}

    output_dir.mkdir(parents=True, exist_ok=True)

    for title in sorted(pages):
        body = pages[title]
        eco = resolve_eco(title, pages, eco_cache)
        name = extract_opening_name(body, title)
        filename = build_filename(eco, name, title, used_files)
        (output_dir / filename).write_text(body, encoding="utf-8")

        stats["pages"] += 1
        if eco:
            stats["with_eco"] += 1
        else:
            stats["unknown_eco"] += 1

    return stats


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "input",
        type=Path,
        nargs="?",
        default=Path("opening-theory/enwikibooks-chess-opening-theory.xml"),
    )
    parser.add_argument(
        "-o",
        "--output-dir",
        type=Path,
        default=Path("opening-theory/pages"),
    )
    args = parser.parse_args()

    if not args.input.is_file():
        raise SystemExit(f"Input not found: {args.input}")

    stats = extract_pages(args.input, args.output_dir)
    print(
        f"Wrote {stats['pages']} files to {args.output_dir} "
        f"({stats['with_eco']} with ECO, {stats['unknown_eco']} UNKNOWN ECO)"
    )


if __name__ == "__main__":
    main()
