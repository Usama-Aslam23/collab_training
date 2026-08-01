"""PGN import/export for user prep lines (tree + comments)."""

from __future__ import annotations

import io
from typing import Any

import chess
import chess.pgn

from chessapp.prep.line_steps import normalize_step
from chessapp.games.models import PrepLine
from chessapp.prep.prep_tree import empty_root, normalize_root, parse_line_storage, wrap_tree


def _edges_from_pgn_node(pgn_node: chess.pgn.ChildNode, board: chess.Board) -> list[dict[str, Any]]:
    edges: list[dict[str, Any]] = []
    for var in pgn_node.variations:
        if var.move is None:
            continue
        san = board.san(var.move)
        b2 = board.copy()
        b2.push(var.move)
        edges.append(
            {
                "san": san,
                "comment": (var.comment or "").strip(),
                "arrows": [],
                "children": _edges_from_pgn_node(var, b2),
            }
        )
    return edges


def pgn_to_tree(pgn_text: str) -> tuple[dict[str, Any], str | None]:
    game = chess.pgn.read_game(io.StringIO(pgn_text.strip()))
    if game is None:
        return empty_root(), "Could not parse PGN"
    board = game.board()
    children = _edges_from_pgn_node(game, board)
    if not children:
        return empty_root(), "PGN has no moves"
    return normalize_root({"comment": (game.comment or "").strip(), "arrows": [], "children": children}), None


def pgn_to_steps(pgn_text: str) -> tuple[list[dict[str, Any]], str | None]:
    """Legacy linear main line only."""
    root, err = pgn_to_tree(pgn_text)
    if err:
        return [], err
    from chessapp.prep.prep_tree import main_line_san

    moves = main_line_san(root)
    from chessapp.prep.line_steps import steps_from_moves

    return steps_from_moves(moves), None


def _export_pgn_variations(pgn_parent: chess.pgn.ChildNode, board: chess.Board, edges: list[dict[str, Any]]) -> None:
    for edge in edges:
        san = edge.get("san")
        if not san:
            continue
        try:
            move = board.parse_san(san)
        except ValueError:
            continue
        child = pgn_parent.add_variation(move)
        comment = (edge.get("comment") or "").strip()
        if comment:
            child.comment = comment
        b2 = board.copy()
        b2.push(move)
        subs = edge.get("children") or []
        if subs:
            _export_pgn_variations(child, b2, subs)


def prep_line_to_pgn(line: PrepLine) -> str:
    root, _ = parse_line_storage(line.line_steps)
    board = chess.Board(line.starting_fen) if line.starting_fen else chess.Board()
    game = chess.pgn.Game()
    game.headers["Event"] = "Chess Prep"
    game.headers["Site"] = "opening-trainer"
    game.headers["Variant"] = line.name
    if line.side:
        game.headers["StudySide"] = line.side
    root_comment = (root.get("comment") or "").strip()
    if root_comment:
        game.comment = root_comment
    _export_pgn_variations(game, board, root.get("children") or [])
    exporter = chess.pgn.StringExporter(headers=True, variations=True, comments=True)
    return str(game.accept(exporter))


def apply_tree_to_line(line: PrepLine, root: dict[str, Any]) -> None:
    line.line_steps = wrap_tree(root)
