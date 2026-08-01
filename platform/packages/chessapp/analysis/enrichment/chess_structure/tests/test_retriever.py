"""Structure RAG retriever tests (keyword path; no API key required)."""

from __future__ import annotations

from pathlib import Path

import pytest

from chessapp.analysis.enrichment.chess_structure.index.chunk_builder import write_structure_chunks
from chessapp.analysis.enrichment.chess_structure.search.retriever import StructureIndex, search_structure_theory

_CHUNKS = Path(__file__).resolve().parents[1] / "index" / "structure_chunks.jsonl"


@pytest.fixture(scope="module", autouse=True)
def ensure_chunks() -> None:
    if not _CHUNKS.is_file() or _CHUNKS.stat().st_size == 0:
        write_structure_chunks(_CHUNKS)


def test_index_loads_chunks() -> None:
    idx = StructureIndex(_CHUNKS)
    idx.load()
    assert idx._chunks


def test_search_carlsbad_fen_filters() -> None:
    fen = "rnbqkb1r/pp3ppp/2p2n2/3p4/3P4/4PN2/PP3PPP/RNBQKB1R w KQkq - 0 6"
    result = search_structure_theory(
        "minority attack queenside",
        fen=fen,
        top_k=3,
    )
    assert result.hits
    ids = {sid for h in result.hits for sid in (h.record.get("structure_ids") or [])}
    assert "carlsbad" in ids


def test_search_with_explicit_structure_ids() -> None:
    result = search_structure_theory(
        "isolated queen pawn plans",
        structure_ids=["isolani"],
        top_k=2,
    )
    assert result.hits
    for h in result.hits:
        assert "isolani" in (h.record.get("structure_ids") or [])
