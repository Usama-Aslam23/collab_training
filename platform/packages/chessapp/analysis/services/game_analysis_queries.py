"""
Reusable queries for game positions with optional engine analysis.
"""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from chessapp.analysis.core.config import settings
from chessapp.analysis.models.engine_analysis import EngineAnalysis
from chessapp.analysis.models.game_position import GamePosition
from chessapp.analysis.models.mistake_tag import MistakeTag
from chessapp.analysis.models.position import Position

from chessapp.analysis.services.stockfish_analysis import ANALYSIS_VERSION

TAG_PRIORITY = {"blunder": 4, "mistake": 3, "inaccuracy": 2, "best": 1}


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

    positions = [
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

    # Important semantics for UI/coach tooling:
    # - `GamePosition` row at ply N represents the position AFTER move N was played
    #   (it contains `move_*` for the move that led to it and `side_to_move` for next player).
    # - `best_move_*` is most useful when it refers to the "best alternative at the decision point"
    #   i.e. the best move FROM the position before the played move.
    #
    # So we shift best-move suggestions down by one ply:
    # - positions[1].best_move_* becomes the engine best move from positions[0] (start position)
    # - positions[i].best_move_* becomes the engine best move from positions[i-1]
    #
    # This keeps eval/mate scores tied to the post-move position while making "best move"
    # align with eval swings (cp_loss) and ChessGrammar calls (which use fen_before).
    if len(positions) >= 2:
        prev_best_uci = positions[0].get("best_move_uci")
        prev_best_san = positions[0].get("best_move_san")
        positions[0]["best_move_uci"] = None
        positions[0]["best_move_san"] = None
        for i in range(1, len(positions)):
            cur_best_uci = positions[i].get("best_move_uci")
            cur_best_san = positions[i].get("best_move_san")
            positions[i]["best_move_uci"] = prev_best_uci
            positions[i]["best_move_san"] = prev_best_san
            prev_best_uci, prev_best_san = cur_best_uci, cur_best_san

    return positions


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
