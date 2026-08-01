#!/usr/bin/env python3
"""Parse the Wikibooks XML dump into opening-theory index JSONL."""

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
from parser.pipeline import build_search_text  # noqa: E402
from parser.xml_dump import iter_opening_theory_pages, parse_xml_page  # noqa: E402


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--xml",
        type=Path,
        default=ROOT / "opening-theory" / "enwikibooks-chess-opening-theory.xml",
    )
    p.add_argument(
        "-o",
        "--output",
        type=Path,
        default=ROOT / "opening-theory" / "index" / "variations_from_xml.jsonl",
    )
    p.add_argument(
        "--lichess-cache",
        type=Path,
        default=ROOT / "opening-theory" / "vendor" / "lichess-openings",
    )
    p.add_argument("--lichess-tsv", type=Path)
    p.add_argument("--no-lichess", action="store_true")
    p.add_argument("--no-download", action="store_true")
    args = p.parse_args()

    if not args.xml.is_file():
        raise SystemExit(f"XML dump not found: {args.xml}")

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

    args.output.parent.mkdir(parents=True, exist_ok=True)
    n = 0
    with args.output.open("w", encoding="utf-8") as out:
        for page in iter_opening_theory_pages(args.xml):
            rec = parse_xml_page(page, source_file=str(args.xml))
            lichess = (
                lichess_index.match_longest_prefix(rec.moves_uci)
                if lichess_index and rec.moves_uci
                else None
            )
            if lichess and lichess.eco and lichess.eco not in (rec.eco_codes or []):
                rec.eco_codes = [*(rec.eco_codes or []), lichess.eco]
            rec.lichess_name = lichess.name if lichess else None
            rec.lichess_eco = lichess.eco if lichess else None
            rec.lichess_pgn = lichess.pgn if lichess else None
            rec.search_text = build_search_text(
                name=rec.name,
                title=rec.title,
                eco_codes=rec.eco_codes,
                moves_san=rec.moves_san,
                prose=rec.prose,
                lines=rec.lines,
                lichess=lichess,
            )
            out.write(json.dumps(rec.to_dict(), ensure_ascii=False) + "\n")
            n += 1

    print(f"Wrote {n} records to {args.output}")


if __name__ == "__main__":
    main()

