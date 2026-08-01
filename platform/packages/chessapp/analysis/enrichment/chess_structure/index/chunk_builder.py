"""Build structure_chunks.jsonl from chess_structure/structures/*.txt (catalog only)."""

from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path
from typing import Any

from chessapp.analysis.enrichment.chess_structure.catalog import PLANNED_STRUCTURES
from chessapp.analysis.enrichment.chess_structure.text_utils import chunk_paragraphs, paragraphs_from_prose

_STRUCTURES_DIR = Path(__file__).resolve().parents[1] / "structures"
_DEFAULT_OUT = Path(__file__).resolve().parent / "structure_chunks.jsonl"


def _catalog_files() -> dict[str, list[dict[str, Any]]]:
    """source_file -> list of structure metadata rows."""
    by_file: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for spec in PLANNED_STRUCTURES:
        if not spec.source_file:
            continue
        by_file[spec.source_file].append(
            {
                "structure_id": spec.id,
                "structure_name": spec.name,
                "family": spec.family,
                "family_label": spec.family_label,
                "status": spec.status,
            }
        )
    return by_file


def build_structure_chunks() -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    by_file = _catalog_files()

    for source_file, metas in sorted(by_file.items()):
        path = _STRUCTURES_DIR / source_file
        if not path.is_file():
            continue
        raw = path.read_text(encoding="utf-8", errors="replace")
        paras = paragraphs_from_prose(raw)
        chunks = chunk_paragraphs(paras, max_chars=1100)
        structure_ids = [m["structure_id"] for m in metas]
        names = [m["structure_name"] for m in metas]
        for idx, text in enumerate(chunks):
            chunk_id = f"{source_file}::{idx}"
            search_text = (
                f"Pawn structure: {', '.join(names)}. "
                f"IDs: {', '.join(structure_ids)}. "
                f"Family: {metas[0]['family_label']}. "
                f"{text}"
            )
            records.append(
                {
                    "id": chunk_id,
                    "source_file": source_file,
                    "chunk_index": idx,
                    "structure_ids": structure_ids,
                    "structure_names": names,
                    "family": metas[0]["family"],
                    "family_label": metas[0]["family_label"],
                    "text": text,
                    "search_text": search_text[:8000],
                }
            )
    return records


def write_structure_chunks(path: Path | None = None) -> int:
    path = path or _DEFAULT_OUT
    records = build_structure_chunks()
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as fh:
        for row in records:
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")
    return len(records)
