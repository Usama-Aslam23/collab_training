"""Structure teaching prose: RAG chunks (structures/) with file fallback."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from chessapp.analysis.enrichment.chess_structure.catalog import PLANNED_STRUCTURES, StructureSpec
from chessapp.analysis.enrichment.chess_structure.text_utils import chunk_paragraphs, paragraphs_from_prose

_STRUCTURES_DIR = Path(__file__).resolve().parent / "structures"


def spec_for_id(structure_id: str) -> StructureSpec | None:
    for spec in PLANNED_STRUCTURES:
        if spec.id == structure_id:
            return spec
    return None


def _structure_prose_path(source_file: str) -> Path | None:
    if not source_file.strip():
        return None
    path = _STRUCTURES_DIR / source_file
    return path if path.is_file() else None


def load_structure_prose(source_file: str, *, max_chars: int = 3200) -> str | None:
    """Fallback: first chunks from structures/ file (no ideas/)."""
    path = _structure_prose_path(source_file)
    if not path:
        return None
    raw = path.read_text(encoding="utf-8", errors="replace")
    paras = paragraphs_from_prose(raw)
    chunks = chunk_paragraphs(paras, max_chars=max_chars)
    if not chunks:
        return None
    out: list[str] = []
    total = 0
    for chunk in chunks[:3]:
        if total + len(chunk) > max_chars:
            remain = max_chars - total - 1
            if remain > 80:
                out.append(chunk[:remain] + "…")
            break
        out.append(chunk)
        total += len(chunk) + 2
    return "\n\n".join(out) if out else None


def theory_excerpt_for_structure(
    structure_id: str,
    *,
    query: str | None = None,
    fen: str | None = None,
    top_k: int = 3,
    max_chars: int = 2800,
) -> str | None:
    """Prefer RAG chunks; fall back to truncated file read."""
    q = (query or "strategic plans and typical piece play").strip()
    try:
        from chessapp.analysis.enrichment.chess_structure.search.retriever import search_structure_theory

        result = search_structure_theory(
            q,
            fen=fen,
            structure_ids=[structure_id],
            top_k=top_k,
        )
        if result.hits:
            parts: list[str] = []
            total = 0
            for h in result.hits:
                text = h.record.get("text") or ""
                if not text:
                    continue
                if total + len(text) > max_chars:
                    remain = max_chars - total - 3
                    if remain > 100:
                        parts.append(text[:remain] + "…")
                    break
                parts.append(text)
                total += len(text) + 2
            if parts:
                return "\n\n".join(parts)
    except Exception:
        pass

    spec = spec_for_id(structure_id)
    if spec and spec.source_file:
        return load_structure_prose(spec.source_file, max_chars=max_chars)
    if spec and spec.notes:
        return spec.notes
    return None


def enrich_structure_hit(
    hit: dict[str, Any],
    *,
    query: str | None = None,
    fen: str | None = None,
    max_prose_chars: int = 2800,
) -> dict[str, Any]:
    spec = spec_for_id(str(hit.get("id") or ""))
    row: dict[str, Any] = {
        "id": hit.get("id"),
        "name": spec.name if spec else hit.get("id"),
        "family": spec.family if spec else None,
        "family_label": spec.family_label if spec else None,
        "status": spec.status if spec else None,
        "side": hit.get("side"),
        "confidence": hit.get("confidence"),
    }
    sid = str(hit.get("id") or "")
    if sid:
        excerpt = theory_excerpt_for_structure(
            sid,
            query=query,
            fen=fen,
            max_chars=max_prose_chars,
        )
        if excerpt:
            row["theory_excerpt"] = excerpt
        if spec and spec.source_file:
            row["source_file"] = spec.source_file
    return row
