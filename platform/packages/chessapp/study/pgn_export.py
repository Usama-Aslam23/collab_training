"""Export repertoire lines as PGN."""

from __future__ import annotations

import chess
import chess.pgn

from chessapp.games.line_steps import flatten_steps
from chessapp.games.models import Course, Line


def line_to_pgn(line: Line, course: Course | None = None) -> str:
    steps = line.get_steps()
    moves = flatten_steps(steps)
    board = chess.Board(line.starting_fen) if line.starting_fen else chess.Board()
    game = chess.pgn.Game()
    game.headers["Event"] = course.title if course else "Chessapp Study"
    game.headers["Site"] = "chessapp"
    game.headers["Variant"] = line.name
    if line.chapter:
        game.headers["Chapter"] = line.chapter
    node = game
    for san in moves:
        try:
            move = board.parse_san(san)
        except ValueError:
            break
        node = node.add_variation(move)
        board.push(move)
    exporter = chess.pgn.StringExporter(headers=True, variations=False, comments=False)
    return str(game.accept(exporter))


def course_to_pgn(course: Course) -> str:
    parts: list[str] = []
    for ln in sorted(course.lines, key=lambda x: (x.chapter or "", x.sort_order)):
        parts.append(line_to_pgn(ln, course))
        parts.append("")
    return "\n".join(parts).strip() + "\n"
