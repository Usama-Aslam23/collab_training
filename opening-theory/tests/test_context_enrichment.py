"""Tests for parent-line and transposition enrichment."""

from __future__ import annotations

import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from search.context_enrichment import build_parent_context, record_is_thin  # noqa: E402
from search.retriever import SearchHit, get_index  # noqa: E402


def test_b5_leaf_is_thin() -> None:
    idx = get_index()
    rec = idx._by_id[
        "Chess Opening Theory/1. d4/1...d5/2. c4/2...c6/3. Nc3/3...Nf6/4. Nf3/4...e6/5. Bg5/5...dxc4/6. e4/6...b5"
    ]
    assert record_is_thin(rec)


def test_b5_gets_parent_context() -> None:
    idx = get_index()
    rec = idx._by_id[
        "Chess Opening Theory/1. d4/1...d5/2. c4/2...c6/3. Nc3/3...Nf6/4. Nf3/4...e6/5. Bg5/5...dxc4/6. e4/6...b5"
    ]
    ctx = build_parent_context(rec, idx._by_id)
    assert ctx
    assert "Semi-Slav" in ctx or "Botvinnik" in ctx or "5. Bg5" in ctx


def test_transposition_peers_on_index() -> None:
    idx = get_index()
    node_id = "Chess Opening Theory/1. e4/1...e5/2. Nf3/2...Nc6/3. Bc4/3...Bc5/4. O-O/4...Nf6/5. d4/5...exd4"
    rec = idx._by_id.get(node_id)
    assert rec, "transposition test node missing from index"
    hit = SearchHit(id=node_id, score=1.0, match_kind="fen", record=rec)
    idx.enrich_hits([hit])
    assert hit.also_reachable_via
