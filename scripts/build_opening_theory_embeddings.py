#!/usr/bin/env python3
"""Build OpenAI embeddings for opening theory hybrid search."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from _trainer_venv import reexec_with_trainer_venv_if_needed  # noqa: E402

reexec_with_trainer_venv_if_needed()

sys.path.insert(0, str(ROOT / "opening-theory"))

try:
    from dotenv import load_dotenv

    load_dotenv(ROOT / "opening-trainer" / "backend" / ".env")
    load_dotenv(ROOT / "backend" / ".env")
except ImportError:
    pass

from search.embeddings import DEFAULT_STORE, DEFAULT_MODEL, build_store  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--index",
        type=Path,
        default=ROOT / "opening-theory" / "index" / "variations_from_xml.jsonl",
    )
    parser.add_argument(
        "-o",
        "--output",
        type=Path,
        default=DEFAULT_STORE,
    )
    parser.add_argument("--model", default=DEFAULT_MODEL)
    args = parser.parse_args()

    records: list[dict] = []
    with args.index.open(encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line:
                records.append(json.loads(line))

    count = build_store(records, path=args.output, model=args.model)
    print(f"Wrote {count} embeddings to {args.output} (model={args.model})")


if __name__ == "__main__":
    main()
