"""Compare a played game against repertoire lines to find opening deviations."""

from __future__ import annotations

import io

import chess
import chess.pgn
from sqlalchemy.orm import Session, joinedload

from ..line_steps import flatten_steps
from ..models import Course, Line
from ..opening_logic import user_to_move


def _parse_game_moves(pgn_text: str) -> tuple[list[str], str | None]:
    game = chess.pgn.read_game(io.StringIO(pgn_text.strip()))
    if game is None:
        raise ValueError("Could not parse PGN")
    board = game.board()
    moves: list[str] = []
    node = game
    while node.variations:
        node = node.variation(0)
        if node.move is None:
            break
        moves.append(board.san(node.move))
        board.push(node.move)
    return moves, board.fen()


def _user_move_indices(moves: list[str], side: str) -> list[int]:
    board = chess.Board()
    indices: list[int] = []
    for i, san in enumerate(moves):
        if user_to_move(board, side):
            indices.append(i)
        board.push_san(san)
    return indices


def _acceptable_at_line(line: Line, index: int) -> list[str]:
    steps = line.get_steps()
    if index < len(steps):
        return steps[index]["moves"]
    flat = flatten_steps(steps)
    if index < len(flat):
        return [flat[index]]
    return []


def _line_matches_prefix(line: Line, moves: list[str], through: int) -> bool:
    flat = line.moves_list()
    if through > len(flat):
        return False
    return moves[:through] == flat[:through]


def analyze_pgn_gaps(
    db: Session,
    pgn_text: str,
    user_side: str,
    *,
    course_id: str | None = None,
    max_plies: int = 50,
) -> dict:
    side = user_side.lower()
    if side not in ("white", "black"):
        raise ValueError("user_side must be 'white' or 'black'")

    moves, final_fen = _parse_game_moves(pgn_text)
    moves = moves[:max_plies]

    query = db.query(Course).options(joinedload(Course.lines)).filter(Course.published.is_(True))
    if course_id:
        query = query.filter(Course.id == course_id)
    courses = query.all()

    lines: list[tuple[Course, Line]] = []
    for c in courses:
        if c.side.lower() != side:
            continue
        for ln in c.lines:
            lines.append((c, ln))

    if not lines:
        return {
            "moves_played": len(moves),
            "final_fen": final_fen,
            "first_gap_ply": None,
            "gaps": [],
            "matched_line": None,
        }

    user_plies = _user_move_indices(moves, side)
    gaps: list[dict] = []
    first_gap: int | None = None
    best_match: tuple[Course, Line, int] | None = None  # course, line, prefix len

    for ply_idx in user_plies:
        played = moves[ply_idx]
        candidates: list[tuple[Course, Line, list[str]]] = []
        for course, line in lines:
            if not _line_matches_prefix(line, moves, ply_idx):
                continue
            acceptable = _acceptable_at_line(line, ply_idx)
            if acceptable:
                candidates.append((course, line, acceptable))
                if best_match is None or ply_idx + 1 > best_match[2]:
                    best_match = (course, line, ply_idx + 1)

        if not candidates:
            gaps.append(
                {
                    "ply": ply_idx + 1,
                    "move_number": ply_idx // 2 + 1,
                    "played_san": played,
                    "book_moves": [],
                    "reason": "No repertoire line matches this position",
                    "course_id": None,
                    "line_id": None,
                    "line_name": None,
                }
            )
            if first_gap is None:
                first_gap = ply_idx
            continue

        all_book = {m for _, _, acc in candidates for m in acc}
        if played not in all_book:
            # prefer line with longest prefix
            course, line, acceptable = max(candidates, key=lambda x: len(line.moves_list()))
            gaps.append(
                {
                    "ply": ply_idx + 1,
                    "move_number": ply_idx // 2 + 1,
                    "played_san": played,
                    "book_moves": sorted(all_book),
                    "reason": "Off-book move",
                    "course_id": course.id,
                    "line_id": line.id,
                    "line_name": line.name,
                    "course_title": course.title,
                }
            )
            if first_gap is None:
                first_gap = ply_idx

    matched = None
    if best_match:
        c, ln, depth = best_match
        matched = {
            "course_id": c.id,
            "course_title": c.title,
            "line_id": ln.id,
            "line_name": ln.name,
            "plies_matched": depth,
        }

    return {
        "moves_played": len(moves),
        "final_fen": final_fen,
        "first_gap_ply": first_gap + 1 if first_gap is not None else None,
        "gaps": gaps,
        "matched_line": matched,
        "in_book_throughout": len(gaps) == 0 and len(user_plies) > 0,
    }
