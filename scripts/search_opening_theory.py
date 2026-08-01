#!/usr/bin/env python3
"""CLI for opening theory RAG retrieval."""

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

from search.embeddings import ensure_openai_env  # noqa: E402
from search.retriever import format_hit_for_agent, search  # noqa: E402

ensure_openai_env()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("query", help="Move sequence or opening name / question")
    parser.add_argument("-k", "--top-k", type=int, default=3)
    parser.add_argument(
        "--index",
        type=Path,
        default=ROOT / "opening-theory" / "index" / "variations_from_xml.jsonl",
    )
    parser.add_argument(
        "--agent-format",
        action="store_true",
        help="Print LLM context blocks instead of raw JSON",
    )
    args = parser.parse_args()

    result = search(args.query, top_k=args.top_k, index_path=args.index)
    if args.agent_format:
        if not result.hits:
            print("No matches.")
            return
        print(f"# query_type: {result.query_type}\n")
        for i, hit in enumerate(result.hits, 1):
            print(f"--- Result {i} ({hit.match_kind}, score={hit.score:.3f}) ---")
            print(format_hit_for_agent(hit))
            print()
    else:
        print(json.dumps(result.to_dict(), indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
