"""Persisted game-level insights (phases, opening variation, mistakes, accuracy)."""

from pydantic import BaseModel, Field


class OpeningVariationInsight(BaseModel):
    name: str = ""
    eco: str = ""
    hierarchy_path: list[str] = Field(default_factory=list)
    # Stable identity: lichess-openings UCI prefix for this named line.
    catalog_uci: str | None = None
    book_exit_move: int | None = None
    book_exit_san: str | None = None
    book_exit_class: str | None = None
    variation_line_san: list[str] = Field(default_factory=list)
    classification_source: str | None = None


class PhaseSegment(BaseModel):
    phase: str
    from_move: int
    to_move: int


class PhasesInsight(BaseModel):
    opening_end_move: int
    middlegame_start_move: int | None = None
    endgame_start_move: int | None = None
    opening_end_eval_cp: int | None = None
    segments: list[PhaseSegment] = Field(default_factory=list)


class MistakeSummaryInsight(BaseModel):
    blunders: int = 0
    mistakes: int = 0
    inaccuracies: int = 0


class AccuracyInsight(BaseModel):
    white: float | None = None
    black: float | None = None
    overall: float | None = None


class MotifCount(BaseModel):
    motif: str
    count: int


class MotifHighlight(BaseModel):
    move: int
    san: str | None = None
    tag_type: str | None = None
    motifs: list[str] = Field(default_factory=list)


class TacticalMotifsInsight(BaseModel):
    top_motifs: list[MotifCount] = Field(default_factory=list)
    themed_move_count: int = 0
    highlights: list[MotifHighlight] = Field(default_factory=list)
    # When ChessGrammar is queued, motifs may be pending even after Stockfish analysis finishes.
    pending_requests: int = 0
    status: str = "complete"  # complete | pending


class GameInsightsPayload(BaseModel):
    version: int = 4
    opening: OpeningVariationInsight
    phases: PhasesInsight
    mistakes: MistakeSummaryInsight
    accuracy: AccuracyInsight
    tactical_motifs: TacticalMotifsInsight = Field(default_factory=TacticalMotifsInsight)
