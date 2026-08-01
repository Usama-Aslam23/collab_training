"""
Reusable queries for game positions with optional engine analysis.
"""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.engine_analysis import EngineAnalysis
from app.models.game_position import GamePosition
from app.models.mistake_tag import MistakeTag
from app.models.position import Position

from app.services.stockfish_analysis import ANALYSIS_VERSION

TAG_PRIORITY = {"blunder": 3, "mistake": 2, "inaccuracy": 1}


def get_game_positions_with_analysis(
    session: Session,
    game_id: int,
    depth: int | None = None,
) -> list[dict]:
    """
    Return game positions for a game ordered by ply_number, each with optional
    engine analysis for the given depth. If depth is None, uses settings.ANALYSIS_DEPTH.
    Left-joins engine_analysis so positions appear even when analysis is missing.
    Uses Position.fen_full as fen when available, else Position.fen_key.

    Each item has: ply_number, game_position_id, fen, move_san, move_uci, side_to_move,
    position_id, eval_cp, mate_score, best_move_uci, best_move_san.
    """
    depth = depth if depth is not None else settings.ANALYSIS_DEPTH

    stmt = (
        select(GamePosition, Position, EngineAnalysis)
        .join(Position, GamePosition.position_id == Position.id)
        .join(
            EngineAnalysis,
            (EngineAnalysis.position_id == GamePosition.position_id)
            & (EngineAnalysis.depth == depth)
            & (EngineAnalysis.analysis_version == ANALYSIS_VERSION),
            isouter=True,
        )
        .where(GamePosition.game_id == game_id)
        .order_by(GamePosition.ply_number)
    )
    rows = session.execute(stmt).all()

    return [
        {
            "ply_number": gp.ply_number,
            "game_position_id": gp.id,
            "fen": pos.fen_full or pos.fen_key,
            "move_san": gp.move_san,
            "move_uci": gp.move_uci,
            "side_to_move": gp.side_to_move,
            "position_id": gp.position_id,
            "eval_cp": ea.eval_cp if ea else None,
            "mate_score": ea.mate_score if ea else None,
            "best_move_uci": ea.best_move_uci if ea else None,
            "best_move_san": ea.best_move_san if ea else None,
        }
        for gp, pos, ea in rows
    ]


def get_mistake_tags_for_game_positions(
    session: Session,
    game_position_ids: list[int],
) -> dict[int, dict]:
    """
    Return the highest-priority mistake tag per game_position_id.
    Priority: blunder > mistake > inaccuracy.
    Keys are game_position_id; value is {"tag_type": str, "cp_loss": int} (score).
    """
    if not game_position_ids:
        return {}
    stmt = select(MistakeTag).where(
        MistakeTag.game_position_id.in_(game_position_ids)
    )
    tags = session.execute(stmt).scalars().all()
    best: dict[int, dict] = {}
    for t in tags:
        priority = TAG_PRIORITY.get(t.tag_type, 0)
        existing = best.get(t.game_position_id)
        if existing is None or priority > TAG_PRIORITY.get(existing["tag_type"], 0):
            best[t.game_position_id] = {"tag_type": t.tag_type, "cp_loss": t.score}
    return best
