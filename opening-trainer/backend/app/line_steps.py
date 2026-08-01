"""Structured line format: steps with branching, comments, and arrows."""

from __future__ import annotations

import json
from typing import Any

import chess

from .opening_logic import user_to_move


def _norm_arrow(a: dict[str, Any]) -> dict[str, str]:
    return {
        "from": str(a.get("from", "")).lower(),
        "to": str(a.get("to", "")).lower(),
        "color": str(a.get("color", "green")),
    }


def normalize_step(raw: dict[str, Any] | str) -> dict[str, Any]:
    if isinstance(raw, str):
        return {"moves": [raw.strip()], "comment": "", "arrows": []}
    moves = raw.get("moves") or raw.get("move") or []
    if isinstance(moves, str):
        moves = [moves]
    moves = [str(m).strip() for m in moves if str(m).strip()]
    if not moves and raw.get("san"):
        moves = [str(raw["san"]).strip()]
    arrows = [_norm_arrow(a) for a in (raw.get("arrows") or []) if a.get("from") and a.get("to")]
    return {
        "moves": moves,
        "comment": str(raw.get("comment") or ""),
        "arrows": arrows,
    }


def steps_from_json(text: str | None) -> list[dict[str, Any]]:
    if not text:
        return []
    data = json.loads(text)
    if not isinstance(data, list):
        return []
    return [normalize_step(s) for s in data]


def steps_from_moves(moves: list[str]) -> list[dict[str, Any]]:
    return [{"moves": [m], "comment": "", "arrows": []} for m in moves]


def flatten_steps(steps: list[dict[str, Any]]) -> list[str]:
    return [s["moves"][0] for s in steps if s.get("moves")]


def steps_to_json(steps: list[dict[str, Any]]) -> str:
    return json.dumps([normalize_step(s) for s in steps])


def steps_with_fen(
    steps: list[dict[str, Any]],
    starting_fen: str | None = None,
) -> list[dict[str, Any]]:
    """Return steps with `fen` set to the position before each step's primary move."""
    try:
        board = chess.Board(starting_fen) if starting_fen else chess.Board()
    except ValueError:
        return [normalize_step(s) for s in steps]
    out: list[dict[str, Any]] = []
    for step in steps:
        norm = normalize_step(step)
        if not norm["moves"]:
            continue
        row = {**norm, "fen": board.fen()}
        out.append(row)
        try:
            board.push_san(norm["moves"][0])
        except ValueError:
            break
    return out


def validate_prefix(steps: list[dict[str, Any]], played: list[str]) -> bool:
    if len(played) > len(steps):
        return False
    for i, san in enumerate(played):
        if san not in steps[i]["moves"]:
            return False
    return True


def validate_steps_on_board(
    steps: list[dict[str, Any]], starting_fen: str | None = None
) -> tuple[bool, str | None]:
    try:
        board = chess.Board(starting_fen) if starting_fen else chess.Board()
    except ValueError as e:
        return False, str(e)
    for i, step in enumerate(steps):
        if not step["moves"]:
            return False, f"Step {i + 1} has no moves"
        try:
            board.push_san(step["moves"][0])
        except ValueError as e:
            return False, f"Step {i + 1} '{step['moves'][0]}': {e}"
        for alt in step["moves"][1:]:
            b2 = board.copy()
            try:
                b2.push_san(alt)
            except ValueError as e:
                return False, f"Step {i + 1} alt '{alt}': {e}"
    return True, None


def compute_opening_state_from_steps(
    steps: list[dict[str, Any]],
    side: str,
    played_san: list[str],
    starting_fen: str | None = None,
    max_plies: int | None = None,
) -> dict[str, Any]:
    effective_steps = steps
    if max_plies is not None and max_plies > 0:
        effective_steps = steps[:max_plies]
    if not validate_prefix(effective_steps, played_san):
        return {"valid": False, "error": "Line does not match this variation."}

    try:
        board = chess.Board(starting_fen) if starting_fen else chess.Board()
    except ValueError as e:
        return {"valid": False, "error": f"Invalid starting FEN: {e}"}

    for san in played_san:
        try:
            board.push_san(san)
        except ValueError as e:
            return {"valid": False, "error": str(e)}

    idx = len(played_san)
    if idx >= len(effective_steps):
        return {
            "valid": True,
            "fen": board.fen(),
            "finished": True,
            "user_to_move": False,
            "opponent_move_san": None,
            "expected_move_san": None,
            "acceptable_moves": None,
            "move_index": idx,
            "step_index": idx,
            "comment": None,
            "arrows": [],
        }

    step = effective_steps[idx]
    comment = step.get("comment") or None
    arrows = step.get("arrows") or []
    acceptable = step["moves"]

    if user_to_move(board, side):
        return {
            "valid": True,
            "fen": board.fen(),
            "finished": False,
            "user_to_move": True,
            "opponent_move_san": None,
            "expected_move_san": acceptable[0],
            "acceptable_moves": acceptable,
            "move_index": idx,
            "step_index": idx,
            "comment": comment,
            "arrows": arrows,
        }

    opp_san = acceptable[0]
    try:
        move = board.parse_san(opp_san)
    except ValueError:
        return {"valid": False, "error": f"Invalid SAN in line data: {opp_san}"}

    board.push(move)
    return {
        "valid": True,
        "fen": board.fen(),
        "finished": False,
        "user_to_move": user_to_move(board, side),
        "opponent_move_san": opp_san,
        "expected_move_san": None,
        "acceptable_moves": None,
        "move_index": idx + 1,
        "step_index": idx,
        "comment": comment,
        "arrows": arrows,
    }
