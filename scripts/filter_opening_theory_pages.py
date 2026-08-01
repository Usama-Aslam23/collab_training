#!/usr/bin/env python3
"""Extract MediaWiki pages whose title starts with 'Chess Opening Theory/'."""

from __future__ import annotations

import argparse
import re
from pathlib import Path

TITLE_PREFIX = "Chess Opening Theory/"
PAGE_START = re.compile(r"^\s*<page>\s*$")
PAGE_END = re.compile(r"^\s*</page>\s*$")
TITLE_LINE = re.compile(r"^\s*<title>(?P<title>.*)</title>\s*$")
FIRST_PAGE = re.compile(r"^\s*<page>")


def filter_pages(input_path: Path, output_path: Path) -> int:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    count = 0

    with input_path.open("r", encoding="utf-8") as src, output_path.open(
        "w", encoding="utf-8"
    ) as out:
        for line in src:
            if FIRST_PAGE.match(line):
                break
            out.write(line)

        page_lines: list[str] = []
        keep_page = False

        def flush_page() -> None:
            nonlocal count, keep_page, page_lines
            if keep_page and page_lines:
                out.writelines(page_lines)
                count += 1
            page_lines = []
            keep_page = False

        page_lines = [line]
        for line in src:
            if PAGE_START.match(line):
                flush_page()
                page_lines = [line]
                continue

            if not page_lines:
                continue

            page_lines.append(line)
            match = TITLE_LINE.match(line)
            if match and match.group("title").startswith(TITLE_PREFIX):
                keep_page = True

            if PAGE_END.match(line):
                flush_page()

        flush_page()
        out.write("</mediawiki>\n")

    return count


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "input",
        type=Path,
        nargs="?",
        default=Path("enwikibooks-latest-pages-articles.xml"),
    )
    parser.add_argument(
        "-o",
        "--output",
        type=Path,
        default=Path("opening-theory/enwikibooks-chess-opening-theory.xml"),
    )
    args = parser.parse_args()

    if not args.input.is_file():
        raise SystemExit(f"Input not found: {args.input}")

    count = filter_pages(args.input, args.output)
    print(f"Wrote {count} pages to {args.output}")


if __name__ == "__main__":
    main()
