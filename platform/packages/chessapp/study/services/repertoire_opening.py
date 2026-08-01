"""Classify a played game against the user's published course repertoire (opening tree)."""

from __future__ import annotations

from sqlalchemy.orm import Session

from chessapp.games.models import ImportedGame
from chessapp.insights.snapshot_user import resolve_user_color
from chessapp.study.services.opening_gaps import analyze_pgn_gaps


def repertoire_opening_for_game(
    session: Session,
    game: ImportedGame,
    *,
    course_id: str | None = None,
    max_plies: int = 50,
) -> dict[str, str | int | None] | None:
    """
    Match ``game.raw_pgn`` against published course lines for the user's color.

    Returns opening label + book-exit fields when a line matches; otherwise None.

    Prep lines are not included yet (course tree only).
    """
    pgn = (game.raw_pgn or "").strip()
    if not pgn:
        return None

    side = resolve_user_color(session, game)
    if side not in ("white", "black"):
        return None

    try:
        result = analyze_pgn_gaps(
            session,
            pgn,
            side,
            course_id=course_id,
            max_plies=max_plies,
        )
    except ValueError:
        return None

    matched = result.get("matched_line")
    if not matched or int(matched.get("plies_matched") or 0) < 1:
        return None

    name = f"{matched['course_title']} · {matched['line_name']}"

    book_exit_move: int | None = None
    book_exit_san: str | None = None
    gaps = result.get("gaps") or []
    if gaps:
        g0 = gaps[0]
        book_exit_move = g0.get("move_number")
        book_exit_san = g0.get("played_san")
    elif result.get("in_book_throughout"):
        book_exit_move = None

    return {
        "name": name,
        "eco": "",
        "book_exit_move": book_exit_move,
        "book_exit_san": book_exit_san,
        "book_exit_class": "repertoire" if gaps else None,
        "repertoire_course_id": matched.get("course_id"),
        "repertoire_line_id": matched.get("line_id"),
        "repertoire_plies_matched": matched.get("plies_matched"),
    }
