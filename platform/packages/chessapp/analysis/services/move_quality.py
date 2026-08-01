"""
Move quality tagging: compute centipawn loss per move and classify as
best / inaccuracy / mistake / blunder; persist in mistake_tags.
"""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from chessapp.analysis.core.config import settings
from chessapp.analysis.models.game import Game
from chessapp.analysis.models.mistake_tag import MistakeTag
from chessapp.analysis.services.game_analysis_queries import get_game_positions_with_analysis
from chessapp.analysis.services.move_eval import analyze_move, classify_error_tag


def classify_cp_loss(cp_loss: int) -> str | None:
    """Backward-compatible alias for error-only classification (no best tag)."""
    return classify_error_tag(cp_loss)


def compute_move_quality_tags_for_game(
    session: Session,
    game_id: int,
) -> dict:
    """
    For each move (ply >= 1), compute cp loss, classify (with best-move tolerance
    and decided-position dampening), and create mistake_tags when not already present.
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
        result = analyze_move(positions, i)
        if result is None:
            continue
        positions_evaluated += 1

        tag_type = result["tag_type"]
        if tag_type is None:
            continue

        game_position_id = positions[i]["game_position_id"]
        score = int(result["effective_cp_loss"])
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
                score=score,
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
