"""Structure theory retrieval: FEN-filtered chunks + keyword / hybrid search."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from chessapp.analysis.enrichment.chess_structure.classifiers import analyze_position

_INDEX_DIR = Path(__file__).resolve().parents[1] / "index"
DEFAULT_CHUNKS = _INDEX_DIR / "structure_chunks.jsonl"
DEFAULT_EMBEDDINGS = _INDEX_DIR / "structure_embeddings.jsonl"

_index_cache: dict[str, Any] = {}


def _tokenize(text: str) -> set[str]:
    return {t for t in re.findall(r"[a-z0-9]+", text.lower()) if len(t) > 2}


def _keyword_score(query: str, search_text: str) -> float:
    q = _tokenize(query)
    if not q:
        return 0.0
    doc = _tokenize(search_text)
    if not doc:
        return 0.0
    overlap = len(q & doc)
    return overlap / len(q)


@dataclass
class StructureChunk:
    record: dict[str, Any]
    score: float = 0.0


@dataclass
class StructureSearchResult:
    query: str
    fen: str | None
    structure_ids: list[str]
    hits: list[StructureChunk] = field(default_factory=list)
    query_type: str = "keyword"
    index_chunk_count: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "query": self.query,
            "fen": self.fen,
            "structure_ids": self.structure_ids,
            "query_type": self.query_type,
            "index_chunk_count": self.index_chunk_count,
            "hit_count": len(self.hits),
            "chunks": [
                {
                    "id": h.record.get("id"),
                    "score": round(h.score, 4),
                    "structure_ids": h.record.get("structure_ids"),
                    "structure_names": h.record.get("structure_names"),
                    "source_file": h.record.get("source_file"),
                    "text": h.record.get("text"),
                }
                for h in self.hits
            ],
            "context_for_agent": self.format_context(),
        }

    def format_context(self, *, max_chars: int = 5500) -> str:
        parts: list[str] = []
        total = 0
        for h in self.hits:
            names = ", ".join(h.record.get("structure_names") or h.record.get("structure_ids") or [])
            block = f"### {names}\n{h.record.get('text', '')}"
            if total + len(block) > max_chars:
                break
            parts.append(block)
            total += len(block) + 2
        return "\n\n---\n\n".join(parts)


class StructureIndex:
    def __init__(self, chunks_path: Path | None = None) -> None:
        self.chunks_path = chunks_path or DEFAULT_CHUNKS
        self._chunks: list[dict[str, Any]] = []
        self._loaded = False
        self._embeddings = None

    def load(self) -> None:
        if self._loaded:
            return
        if self.chunks_path.is_file():
            with self.chunks_path.open(encoding="utf-8") as fh:
                for line in fh:
                    line = line.strip()
                    if line:
                        self._chunks.append(json.loads(line))
        self._loaded = True
        from chessapp.analysis.enrichment.chess_structure.search.embeddings import EmbeddingStore

        store = EmbeddingStore(DEFAULT_EMBEDDINGS)
        self._embeddings = store if store.available else None

    def search(
        self,
        query: str,
        *,
        fen: str | None = None,
        structure_ids: list[str] | None = None,
        top_k: int = 4,
    ) -> StructureSearchResult:
        self.load()
        query = query.strip()
        allowed: set[str] | None = None
        if structure_ids:
            allowed = set(structure_ids)
        elif fen:
            analysis = analyze_position(fen)
            allowed = {h["id"] for h in (analysis.get("structures") or [])[:5]}
            if analysis.get("primary_structure"):
                allowed.add(analysis["primary_structure"])

        pool = self._chunks
        if allowed:
            pool = [
                c
                for c in self._chunks
                if allowed & set(c.get("structure_ids") or [])
            ]

        result = StructureSearchResult(
            query=query,
            fen=fen,
            structure_ids=sorted(allowed) if allowed else [],
            index_chunk_count=len(self._chunks),
        )

        if not pool or not query:
            return result

        kw_scored: list[tuple[dict[str, Any], float]] = []
        for chunk in pool:
            s = _keyword_score(query, chunk.get("search_text") or chunk.get("text") or "")
            if s > 0:
                kw_scored.append((chunk, s))
        kw_scored.sort(key=lambda x: -x[1])

        merged_scores: dict[str, float] = {}
        for chunk, s in kw_scored[: top_k * 3]:
            cid = chunk["id"]
            merged_scores[cid] = max(merged_scores.get(cid, 0), s * 0.45)

        if self._embeddings and self._embeddings.available:
            try:
                from chessapp.analysis.enrichment.chess_structure.search.embeddings import embed_query

                qvec = embed_query(query, model=self._embeddings.model)
                for cid, sim in self._embeddings.search(qvec, top_k=top_k * 4):
                    chunk = next((c for c in pool if c["id"] == cid), None)
                    if chunk:
                        merged_scores[cid] = merged_scores.get(cid, 0) + sim * 0.55
                result.query_type = "hybrid"
            except Exception:
                result.query_type = "keyword"
        else:
            result.query_type = "keyword"

        if not merged_scores and kw_scored:
            for chunk, s in kw_scored[:top_k]:
                merged_scores[chunk["id"]] = s

        if not merged_scores and pool:
            for chunk in pool[:top_k]:
                merged_scores[chunk["id"]] = 0.1

        by_id = {c["id"]: c for c in pool}
        ranked = sorted(merged_scores.items(), key=lambda x: -x[1])[:top_k]
        result.hits = [
            StructureChunk(record=by_id[cid], score=score) for cid, score in ranked if cid in by_id
        ]
        return result


def get_structure_index(chunks_path: Path | None = None) -> StructureIndex:
    key = str(chunks_path or DEFAULT_CHUNKS)
    if key not in _index_cache:
        _index_cache[key] = StructureIndex(chunks_path)
    return _index_cache[key]


def search_structure_theory(
    query: str,
    *,
    fen: str | None = None,
    structure_ids: list[str] | None = None,
    top_k: int = 4,
) -> StructureSearchResult:
    return get_structure_index().search(
        query,
        fen=fen,
        structure_ids=structure_ids,
        top_k=top_k,
    )
