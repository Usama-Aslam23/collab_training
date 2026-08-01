#!/usr/bin/env python3
"""Generate a theory tree + FEN transposition index from the XML-derived variations JSONL.

Inputs:
  - opening-theory/index/variations_from_xml.jsonl (records from scripts/parse_opening_theory_xml.py)

Outputs:
  - opening-theory/index/theory_tree.jsonl: one node per page id with parent/children and move/position fields
  - opening-theory/index/fen_index.jsonl: groups node ids by fen_key (normalized FEN, ignoring clocks)

fen_key is: "<board> <turn> <castling> <ep>" (the first 4 fields of FEN).
"""

from __future__ import annotations

import argparse
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]

DEFAULT_INPUT = ROOT / "opening-theory" / "index" / "variations_from_xml.jsonl"
DEFAULT_TREE = ROOT / "opening-theory" / "index" / "theory_tree.jsonl"
DEFAULT_FEN_INDEX = ROOT / "opening-theory" / "index" / "fen_index.jsonl"


def fen_key(fen: str | None) -> str | None:
    if not fen:
        return None
    parts = fen.split()
    if len(parts) < 4:
        return None
    return " ".join(parts[:4])


def parent_id(node_id: str) -> str | None:
    if "/" not in node_id:
        return None
    head, _, _tail = node_id.rpartition("/")
    return head or None


@dataclass
class Node:
    id: str
    parent_id: str | None
    depth: int
    segment: str
    name: str | None
    title: str | None
    eco_codes: list[str]
    moves_san: str | None
    moves_uci: str | None
    fen: str | None
    fen_key: str | None
    page_type: str | None
    exclude_from_rag: bool
    children: list[str]
    sources: list[str]

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "parent_id": self.parent_id,
            "depth": self.depth,
            "segment": self.segment,
            "name": self.name,
            "title": self.title,
            "eco_codes": self.eco_codes,
            "moves_san": self.moves_san,
            "moves_uci": self.moves_uci,
            "fen": self.fen,
            "fen_key": self.fen_key,
            "page_type": self.page_type,
            "exclude_from_rag": self.exclude_from_rag,
            "children": self.children,
            "sources": self.sources,
        }


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    p.add_argument("--tree-out", type=Path, default=DEFAULT_TREE)
    p.add_argument("--fen-out", type=Path, default=DEFAULT_FEN_INDEX)
    args = p.parse_args()

    if not args.input.is_file():
        raise SystemExit(f"Input not found: {args.input}")

    # First pass: load records.
    records: list[dict[str, Any]] = []
    by_id: dict[str, dict[str, Any]] = {}
    with args.input.open(encoding="utf-8") as fh:
        for raw in fh:
            line = raw.strip()
            if not line:
                continue
            r = json.loads(line)
            rid = str(r.get("id") or "")
            if not rid:
                continue
            records.append(r)
            by_id[rid] = r

    # Build parent/children relationships.
    children: dict[str, list[str]] = {}
    for r in records:
        rid = r["id"]
        pid = parent_id(rid)
        if pid:
            children.setdefault(pid, []).append(rid)
        children.setdefault(rid, [])

    for pid, kids in children.items():
        kids.sort()

    # Build nodes and fen index.
    fen_groups: dict[str, list[str]] = {}
    nodes: list[Node] = []
    for r in records:
        rid = r["id"]
        pid = parent_id(rid)
        seg = rid.split("/")[-1]
        depth = rid.count("/")
        fk = fen_key(r.get("fen"))
        if fk:
            fen_groups.setdefault(fk, []).append(rid)
        nodes.append(
            Node(
                id=rid,
                parent_id=pid,
                depth=depth,
                segment=seg,
                name=r.get("name"),
                title=r.get("title"),
                eco_codes=list(r.get("eco_codes") or []),
                moves_san=r.get("moves_san"),
                moves_uci=r.get("moves_uci"),
                fen=r.get("fen"),
                fen_key=fk,
                page_type=r.get("page_type"),
                exclude_from_rag=bool(r.get("exclude_from_rag")),
                children=list(children.get(rid) or []),
                sources=[rid],  # 1:1 with pages for now; future: merge pages into node
            )
        )

    # Write tree JSONL (sorted by depth then id for easy browsing).
    args.tree_out.parent.mkdir(parents=True, exist_ok=True)
    nodes.sort(key=lambda n: (n.depth, n.id))
    with args.tree_out.open("w", encoding="utf-8") as out:
        for n in nodes:
            out.write(json.dumps(n.to_dict(), ensure_ascii=False) + "\n")

    # Write fen index JSONL (only groups with 2+ nodes are meaningful transpositions).
    args.fen_out.parent.mkdir(parents=True, exist_ok=True)
    with args.fen_out.open("w", encoding="utf-8") as out:
        for fk, ids in sorted(fen_groups.items(), key=lambda x: (-len(x[1]), x[0])):
            if len(ids) < 2:
                continue
            ids_sorted = sorted(ids)
            out.write(json.dumps({"fen_key": fk, "node_ids": ids_sorted}, ensure_ascii=False) + "\n")

    print(f"Loaded {len(records)} records from {args.input}")
    print(f"Wrote tree: {args.tree_out} ({len(nodes)} nodes)")
    n_trans = sum(1 for ids in fen_groups.values() if len(ids) >= 2)
    print(f"Wrote fen index: {args.fen_out} ({n_trans} transposition groups)")


if __name__ == "__main__":
    main()

