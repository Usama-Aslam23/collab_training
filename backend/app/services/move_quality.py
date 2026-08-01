"""
Move quality tagging: compute centipawn loss per move and classify as
inaccuracy / mistake / blunder; persist in mistake_tags.
"""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.game import Game
from app.models.mistake_tag import MistakeTag
from app.services.game_analysis_queries import get_game_positions_with_analysis


def classify_cp_loss(cp_loss: int) -> str | None:
    """
    Classify centipawn loss into tag type. Returns None if below threshold.
    Thresholds (in pawns -> centipawns):
    - Inaccuracy: 0.75–1.25 pawns (75–124 cp)
    - Mistake: 1.25–2.75 pawns (125–274 cp)
    - Blunder: 2.75+ pawns (275+ cp)
    """
    if cp_loss < 75:
        return None
    if cp_loss < 125:
        return "inaccuracy"
    if cp_loss < 275:
        return "mistake"
    return "blunder"


def compute_move_quality_tags_for_game(
    session: Session,
    game_id: int,
) -> dict:
    """
    For each move (ply >= 1), compute cp loss from eval swing (white-relative),
    classify, and create mistake_tags when not already present.
    Returns summary: game_id, tags_created, tags_skipped, positions_evaluated, message.
    """
    game = session.execute(select(Game).where(Game.id == game_id)).scalars().first()
    if game is None:
        return {
            "game_id": game_id,
            "tags_created": 0,
            "tags_skipped": 0,
            "positions_evaluated": 0,
            "message": "Game not found",
        }

    depth = settings.ANALYSIS_DEPTH
    positions = get_game_positions_with_analysis(session, game_id, depth=depth)
    tags_created = 0
    tags_skipped = 0
    positions_evaluated = 0

    for i in range(1, len(positions)):
        eval_before = positions[i - 1].get("eval_cp")
        eval_after = positions[i].get("eval_cp")
        if eval_before is None or eval_after is None:
            continue
        positions_evaluated += 1

        # Eval is white-relative. Who made the move to reach this position?
        # At positions[i], side_to_move is who moves next; the move was made by the other side.
        white_moved = positions[i]["side_to_move"] == "black"
        if white_moved:
            cp_loss = eval_before - eval_after
        else:
            cp_loss = eval_after - eval_before

        if cp_loss <= 0:
            continue

        tag_type = classify_cp_loss(cp_loss)
        if tag_type is None:
            continue

        game_position_id = positions[i]["game_position_id"]
        existing = session.execute(
            select(MistakeTag).where(
                MistakeTag.game_position_id == game_position_id,
                MistakeTag.tag_type == tag_type,
            )
        ).scalars().first()
        if existing:
            tags_skipped += 1
            continue

        session.add(
            MistakeTag(
                game_position_id=game_position_id,
                tag_type=tag_type,
                score=cp_loss,
                notes="Computed from eval swing",
            )
        )
        tags_created += 1

    return {
        "game_id": game_id,
        "tags_created": tags_created,
        "tags_skipped": tags_skipped,
        "positions_evaluated": positions_evaluated,
        "message": "Move quality tagging complete",
    }
