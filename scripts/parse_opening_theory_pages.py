#!/usr/bin/env python3
"""Parse Wikibooks opening pages into JSONL; join Lichess opening names by UCI prefix."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PARSER_ROOT = ROOT / "opening-theory"
if str(PARSER_ROOT) not in sys.path:
    sys.path.insert(0, str(PARSER_ROOT))

from parser.lichess import LichessIndex, load_lichess_openings, load_tsv_text  # noqa: E402
from parser.pipeline import parse_pages_dir  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--pages-dir",
        type=Path,
        default=ROOT / "opening-theory" / "pages",
    )
    parser.add_argument(
        "-o",
        "--output",
        type=Path,
        default=ROOT / "opening-theory" / "index" / "variations.jsonl",
    )
    parser.add_argument(
        "--lichess-cache",
        type=Path,
        default=ROOT / "opening-theory" / "vendor" / "lichess-openings",
    )
    parser.add_argument(
        "--lichess-tsv",
        type=Path,
        help="Optional single merged TSV (eco, name, pgn) instead of downloading a-e",
    )
    parser.add_argument(
        "--no-lichess",
        action="store_true",
        help="Skip Lichess join (no canonical names / extra ECO)",
    )
    parser.add_argument(
        "--no-download",
        action="store_true",
        help="Use cached Lichess TSV only; do not fetch from GitHub",
    )
    args = parser.parse_args()

    lichess_index: LichessIndex | None = None
    if not args.no_lichess:
        if args.lichess_tsv and args.lichess_tsv.is_file():
            rows = load_tsv_text(args.lichess_tsv.read_text(encoding="utf-8"))
        else:
            rows = load_lichess_openings(
                cache_dir=args.lichess_cache,
                download=not args.no_download,
            )
        if rows:
            lichess_index = LichessIndex(rows)
            print(f"Lichess index: {len(lichess_index)} positions", file=sys.stderr)
        else:
            print("Warning: no Lichess openings loaded", file=sys.stderr)

    if not args.pages_dir.is_dir():
        raise SystemExit(f"Pages directory not found: {args.pages_dir}")

    records = parse_pages_dir(args.pages_dir, lichess_index=lichess_index)

    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("w", encoding="utf-8") as out:
        for rec in records:
            out.write(json.dumps(rec.to_dict(), ensure_ascii=False) + "\n")

    stats = summarize(records)
    print(json.dumps(stats, indent=2))
    print(f"Wrote {len(records)} records to {args.output}")


def summarize(records) -> dict:
    by_type: dict[str, int] = {}
    with_moves = with_lichess = excluded = parse_ok = 0
    for r in records:
        by_type[r.page_type] = by_type.get(r.page_type, 0) + 1
        if r.moves_san:
            with_moves += 1
        if r.lichess_name:
            with_lichess += 1
        if r.exclude_from_rag:
            excluded += 1
        if r.moves_parse_ok:
            parse_ok += 1
    return {
        "total": len(records),
        "by_page_type": by_type,
        "with_moves_san": with_moves,
        "moves_parse_ok": parse_ok,
        "lichess_matched": with_lichess,
        "exclude_from_rag": excluded,
    }


if __name__ == "__main__":
    main()
