#!/usr/bin/env python3
"""Evaluate opening-theory retrieval against a small query set.

Format: JSONL rows with:
  - id: string
  - query: string
  - expect_any: list[str] (acceptable hit ids)
  - notes: optional string
"""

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

from search.embeddings import ensure_openai_env  # noqa: E402
from search.retriever import search  # noqa: E402

ensure_openai_env()


def load_queries(path: Path) -> list[dict]:
    rows: list[dict] = []
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line:
            continue
        rows.append(json.loads(line))
    return rows


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--queries",
        type=Path,
        default=ROOT / "opening-theory" / "evals" / "queries.jsonl",
        help="JSONL eval set",
    )
    p.add_argument("-k", "--top-k", type=int, default=5)
    args = p.parse_args()

    if not args.queries.is_file():
        raise SystemExit(f"Eval file not found: {args.queries}")

    rows = load_queries(args.queries)
    if not rows:
        raise SystemExit("No eval rows found.")

    total = 0
    pass_k = 0
    failures: list[dict] = []

    for row in rows:
        qid = str(row.get("id") or "").strip() or f"row-{total+1}"
        query = str(row.get("query") or "").strip()
        expect_any = row.get("expect_any") or []
        expect_ambiguous = bool(row.get("expect_ambiguous"))
        conversation = row.get("conversation")
        if not query:
            continue
        if not expect_ambiguous and (
            not isinstance(expect_any, list) or not expect_any
        ):
            continue

        total += 1
        conv = conversation if isinstance(conversation, list) else None
        result = search(query, top_k=args.top_k, conversation_messages=conv)
        got_ids = [h.id for h in result.hits]
        if expect_ambiguous:
            ok = result.anchoring_required and result.query_type == "ambiguous_continuation"
        else:
            ok = any(e in got_ids for e in expect_any)
        if ok:
            pass_k += 1
        else:
            failures.append(
                {
                    "id": qid,
                    "query": query,
                    "query_type": result.query_type,
                    "expected": expect_any,
                    "got": [
                        {
                            "id": h.id,
                            "match_kind": h.match_kind,
                            "score": round(h.score, 4),
                            "title": h.record.get("title") or h.record.get("name"),
                        }
                        for h in result.hits
                    ],
                }
            )

    if total == 0:
        raise SystemExit("No valid eval rows (need query + expect_any[]).")

    rate = pass_k / total
    print(f"pass@{args.top_k}: {pass_k}/{total} ({rate:.1%})")
    if failures:
        print("\nFailures:")
        for f in failures:
            print(f"\n- {f['id']}: {f['query']}  (type={f['query_type']})")
            print(f"  expected any: {', '.join(f['expected'])}")
            print("  got:")
            for g in f["got"]:
                print(
                    f"    - {g['match_kind']:<8} {g['score']:<7} {g['id']}  ({g['title']})"
                )


if __name__ == "__main__":
    main()

