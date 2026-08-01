"""Pawn structure analysis API schemas."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class StructurePrimaryOut(BaseModel):
    id: str
    name: str | None = None


class PositionFeaturesOut(BaseModel):
    """Pawn-geometry facts (from extract_position_features), not named structures."""

    compact: dict[str, Any] = Field(default_factory=dict)
    summary: list[str] = Field(default_factory=list)
    glossary: dict[str, str] = Field(default_factory=dict)


class StructureHitOut(BaseModel):
    id: str | None = None
    name: str | None = None
    family: str | None = None
    family_label: str | None = None
    status: str | None = None
    side: str | None = None
    confidence: float | None = None
    theory_excerpt: str | None = None
    source_file: str | None = None


class PawnStructureAnalyzeResponse(BaseModel):
    fen: str
    position_features: PositionFeaturesOut | None = None
    primary_structure: StructurePrimaryOut | None = None
    structures: list[StructureHitOut] = Field(default_factory=list)
    structure_count: int = 0
    structure_rag_hit_count: int = 0
    structure_context_for_agent: str | None = None
    reply_instructions: str | None = None
