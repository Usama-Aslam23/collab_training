#!/usr/bin/env python3
"""Build OpenAI embeddings for structure-theory hybrid search."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from _trainer_venv import reexec_with_trainer_venv_if_needed  # noqa: E402

reexec_with_trainer_venv_if_needed()
sys.path.insert(0, str(ROOT))

try:
    from dotenv import load_dotenv

    load_dotenv(ROOT / "opening-trainer" / "backend" / ".env")
    load_dotenv(ROOT / "backend" / ".env")
except ImportError:
    pass

from chess_structure.search.embeddings import (  # noqa: E402
    DEFAULT_MODEL,
    DEFAULT_STORE,
    build_embedding_store,
)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--chunks",
        type=Path,
        default=ROOT / "chess_structure" / "index" / "structure_chunks.jsonl",
    )
    parser.add_argument("-o", "--output", type=Path, default=DEFAULT_STORE)
    parser.add_argument("--model", default=DEFAULT_MODEL)
    args = parser.parse_args()

    chunks: list[dict] = []
    with args.chunks.open(encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line:
                chunks.append(json.loads(line))

    count = build_embedding_store(chunks, path=args.output, model=args.model)
    print(f"Wrote {count} embeddings to {args.output} (model={args.model})")


if __name__ == "__main__":
    main()
