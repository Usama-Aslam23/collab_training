from __future__ import annotations

from dataclasses import dataclass, field

import chess


@dataclass
class MultipvLine:
    """One Stockfish multipv root line."""

    multipv_index: int
    root_move: chess.Move
    eval_cp: int | None
    mate_plies: int | None
    pv_moves: list[chess.Move]


@dataclass
class RawMotifHit:
    """Motif detected on one transition of a PV sequence."""

    motif: str
    tier: int  # 1 strict, 2 sequence, 3 engine-pattern
    step_index: int  # transition index in sequence (0 = root move)


@dataclass
class ValidatedMotifResult:
    motif: str
    associated_move_uci: str
    pv_line_uci: str
    confidence: float
    eval_impact_cp: int | None
    eval_impact_mate_plies: int | None
    engine_confirmed: bool
    model_agreed: bool
    model_probability: float | None = None
    tier: int = 1
