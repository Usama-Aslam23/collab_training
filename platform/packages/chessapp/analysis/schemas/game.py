from datetime import datetime

from pydantic import BaseModel

from chessapp.analysis.schemas.game_insights import GameInsightsPayload
from chessapp.analysis.schemas.opening import OpeningInfo


class VerifiedTacticalMotif(BaseModel):
    """Tactical motif from ChessGrammar (pattern + forcing line when available)."""

    motif: str
    associated_move_uci: str
    pv_line_uci: str
    confidence: float
    eval_impact_cp: int | None = None
    eval_impact_mate_plies: int | None = None
    engine_confirmed: bool = True
    model_agreed: bool = False
    model_probability: float | None = None
    tier: int = 1
    source: str = "chessgrammar"


class GameSummary(BaseModel):
    id: int
    white_player: str
    black_player: str
    result: str
    source: str
    played_at: datetime | None
    opening_name: str | None

    model_config = {"from_attributes": True}


class GameListResponse(BaseModel):
    games: list[GameSummary]


class GamePositionDetail(BaseModel):
    ply_number: int
    move_number: int | None = None
    fen: str
    move_san: str | None
    move_uci: str | None
    side_to_move: str
    position_id: int
    eval_cp: int | None
    mate_score: int | None
    best_move_uci: str | None
    best_move_san: str | None
    tag_type: str | None = None
    cp_loss: int | None = None
    phase: str | None = None
    themes: list[VerifiedTacticalMotif] = []
    opening_data: OpeningInfo | None = None
    structure_ids: list[str] = []
    primary_structure_id: str | None = None


class GameDetailResponse(BaseModel):
    id: int
    white_player: str
    black_player: str
    result: str
    source: str
    played_at: datetime | None
    opening_name: str | None
    time_control: str | None
    raw_pgn: str
    insights_status: str = "pending"
    insights: GameInsightsPayload | None = None
    positions: list[GamePositionDetail]

    model_config = {"from_attributes": True}


class PGNImportRequest(BaseModel):
    user_id: int
    source: str
    pgn: str
    source_game_id: str | None = None
    opening_name: str | None = None
    auto_analyze: bool = True


class PGNImportResponse(BaseModel):
    game_id: int
    positions_created: int
    game_positions_created: int
    insights_status: str = "pending"
    message: str = "PGN imported successfully"
