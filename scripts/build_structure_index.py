#!/usr/bin/env python3
"""Build structure_chunks.jsonl from chess_structure/structures/ (catalog-linked only)."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from _trainer_venv import reexec_with_trainer_venv_if_needed  # noqa: E402

reexec_with_trainer_venv_if_needed()
sys.path.insert(0, str(ROOT))

from chess_structure.index.chunk_builder import write_structure_chunks  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "-o",
        "--output",
        type=Path,
        default=ROOT / "chess_structure" / "index" / "structure_chunks.jsonl",
    )
    args = parser.parse_args()
    n = write_structure_chunks(args.output)
    print(f"Wrote {n} chunks to {args.output}")


if __name__ == "__main__":
    main()
