"""Variation tree for chess prep lines (branches, training, PGN)."""

from __future__ import annotations

import json
import random
from typing import Any

import chess

from chessapp.games.line_steps import normalize_step, steps_from_json
from .opening_logic import user_to_move


def empty_root() -> dict[str, Any]:
    return {"comment": "", "arrows": [], "children": []}


def normalize_edge(raw: dict[str, Any]) -> dict[str, Any]:
    san = str(raw.get("san") or raw.get("move") or "").strip()
    arrows = raw.get("arrows") or []
    children = raw.get("children") or []
    return {
        "san": san,
        "comment": str(raw.get("comment") or ""),
        "arrows": arrows if isinstance(arrows, list) else [],
        "children": [normalize_edge(c) for c in children if isinstance(c, dict)],
    }


def normalize_root(raw: dict[str, Any] | None) -> dict[str, Any]:
    if not raw:
        return empty_root()
    return {
        "comment": str(raw.get("comment") or ""),
        "arrows": raw.get("arrows") or [],
        "children": [normalize_edge(c) for c in (raw.get("children") or []) if isinstance(c, dict)],
    }


def wrap_tree(root: dict[str, Any]) -> str:
    return json.dumps({"v": 2, "root": normalize_root(root)})


def parse_line_storage(text: str | None) -> tuple[dict[str, Any], bool]:
    """Return (root, is_tree)."""
    if not text:
        return empty_root(), True
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        return empty_root(), True
    if isinstance(data, dict) and data.get("v") == 2:
        return normalize_root(data.get("root")), True
    if isinstance(data, list):
        return linear_steps_to_tree([normalize_step(s) for s in data]), True
    return empty_root(), True


def linear_steps_to_tree(steps: list[dict[str, Any]]) -> dict[str, Any]:
    root = empty_root()
    node = root
    for step in steps:
        moves = step.get("moves") or []
        if not moves:
            continue
        for i, san in enumerate(moves):
            san = str(san).strip()
            if not san:
                continue
            edge = _find_child(node, san)
            if not edge:
                edge = {"san": san, "comment": "", "arrows": [], "children": []}
                node["children"].append(edge)
            if i == 0:
                edge["comment"] = step.get("comment") or edge.get("comment") or ""
                edge["arrows"] = step.get("arrows") or edge.get("arrows") or []
            node = edge
    return root


def _find_child(node: dict[str, Any], san: str) -> dict[str, Any] | None:
    for c in node.get("children") or []:
        if c.get("san") == san:
            return c
    return None


def main_line_san(root: dict[str, Any]) -> list[str]:
    out: list[str] = []
    node = root
    while node.get("children"):
        edge = node["children"][0]
        if not edge.get("san"):
            break
        out.append(edge["san"])
        node = edge
    return out


def count_branches(root: dict[str, Any]) -> int:
    """Number of edges (variations) in the tree."""
    n = 0

    def walk(node: dict[str, Any]) -> None:
        nonlocal n
        for c in node.get("children") or []:
            if c.get("san"):
                n += 1
            walk(c)

    walk(root)
    return n


def board_at_path(starting_fen: str | None, played_san: list[str]) -> tuple[chess.Board | None, str | None]:
    try:
        board = chess.Board(starting_fen) if starting_fen else chess.Board()
    except ValueError as e:
        return None, str(e)
    for san in played_san:
        try:
            board.push_san(san)
        except ValueError as e:
            return None, str(e)
    return board, None


def enrich_tree_with_fens(root: dict[str, Any], starting_fen: str | None = None) -> dict[str, Any]:
    """Attach `fen` to root (before moves) and each edge (after that edge's SAN)."""
    root = normalize_root(root)
    try:
        board = chess.Board(starting_fen) if starting_fen else chess.Board()
    except ValueError:
        return root

    def walk_node(node: dict[str, Any], board: chess.Board) -> dict[str, Any]:
        out: dict[str, Any] = {
            "comment": node.get("comment") or "",
            "arrows": node.get("arrows") or [],
            "fen": board.fen(),
            "children": [],
        }
        for edge in node.get("children") or []:
            san = str(edge.get("san") or "").strip()
            if not san:
                continue
            b2 = board.copy()
            try:
                b2.push_san(san)
            except ValueError:
                continue
            child = walk_node(edge, b2)
            child["san"] = san
            out["children"].append(child)
        return out

    return walk_node(root, board)


def node_after_path(root: dict[str, Any], played_san: list[str]) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    """Return (container_node, last_edge) after playing path. None if invalid."""
    node = root
    last_edge: dict[str, Any] | None = None
    for san in played_san:
        edge = _find_child(node, san)
        if not edge:
            return None, None
        last_edge = edge
        node = edge
    return node, last_edge


def validate_path(root: dict[str, Any], played_san: list[str]) -> bool:
    return node_after_path(root, played_san)[0] is not None


def validate_tree_on_board(root: dict[str, Any], starting_fen: str | None = None) -> tuple[bool, str | None]:
    def walk(node: dict[str, Any], board: chess.Board) -> tuple[bool, str | None]:
        for edge in node.get("children") or []:
            san = edge.get("san")
            if not san:
                return False, "Empty move in tree"
            b2 = board.copy()
            try:
                b2.push_san(san)
            except ValueError as e:
                return False, f"Invalid '{san}': {e}"
            ok, err = walk(edge, b2)
            if not ok:
                return False, err
        return True, None

    try:
        board = chess.Board(starting_fen) if starting_fen else chess.Board()
    except ValueError as e:
        return False, str(e)
    return walk(root, board)


def list_leaf_paths(root: dict[str, Any]) -> list[list[str]]:
    """All complete lines (root to leaf). First entry is the main line (leftmost branches)."""
    leaves: list[list[str]] = []

    def walk(prefix: list[str]) -> None:
        node = root
        for san in prefix:
            edge = _find_child(node, san)
            if not edge:
                return
            node = edge
        children = [c for c in (node.get("children") or []) if c.get("san")]
        if not children:
            if prefix:
                leaves.append(list(prefix))
            return
        for c in children:
            walk(prefix + [c["san"]])

    walk([])
    return leaves


def list_training_units_dfs(root: dict[str, Any]) -> list[tuple[list[str], list[str]]]:
    """
    Tree-order training: depth-first leaf traversal (same order as list_leaf_paths).

    For each leaf after the first, start_path is the longest common prefix with the
    previous leaf — the position you backtrack to before playing the next branch.
    The first leaf always starts from the root ([]).
    """
    leaves = list_leaf_paths(root)
    if not leaves:
        return []
    units: list[tuple[list[str], list[str]]] = [( [], list(leaves[0]) )]
    for i in range(1, len(leaves)):
        start = common_prefix(leaves[i - 1], leaves[i])
        units.append((start, list(leaves[i])))
    return units


def training_unit_label(start_path: list[str], target_path: list[str]) -> str:
    if not start_path:
        return " ".join(target_path)
    suffix = target_path[len(start_path) :]
    fork = " ".join(start_path)
    return f"{fork} → {' '.join(suffix)}" if suffix else " ".join(target_path)


def common_prefix(a: list[str], b: list[str]) -> list[str]:
    out: list[str] = []
    for i in range(min(len(a), len(b))):
        if a[i] != b[i]:
            break
        out.append(a[i])
    return out


def compute_opening_state_for_target(
    root: dict[str, Any],
    side: str,
    played_san: list[str],
    target_path: list[str],
    starting_fen: str | None = None,
) -> dict[str, Any]:
    """Train one named line: opponent moves follow target_path exactly."""
    if not target_path:
        return {"valid": False, "error": "target_path is empty"}
    if len(played_san) > len(target_path) or played_san != target_path[: len(played_san)]:
        return {"valid": False, "error": "Played moves do not match this variation."}
    if not validate_path(root, played_san):
        return {"valid": False, "error": "Move is not in your prep tree."}

    board, err = board_at_path(starting_fen, played_san)
    if err:
        return {"valid": False, "error": err}

    if len(played_san) >= len(target_path):
        _, last_edge = node_after_path(root, played_san)
        return {
            "valid": True,
            "fen": board.fen(),
            "finished": True,
            "user_to_move": False,
            "opponent_move_san": None,
            "expected_move_san": None,
            "acceptable_moves": None,
            "move_index": len(played_san),
            "step_index": len(played_san),
            "comment": (last_edge.get("comment") if last_edge else None) or None,
            "arrows": (last_edge.get("arrows") if last_edge else []) or [],
            "branch_options": None,
        }

    next_san = target_path[len(played_san)]
    container, last_edge = node_after_path(root, played_san)
    assert container is not None
    if next_san not in [c["san"] for c in container.get("children") or []]:
        return {"valid": False, "error": f"{next_san} is not in the tree here."}

    edge = _find_child(container, next_san)
    assert edge is not None
    comment = (edge.get("comment") or "").strip() or None
    arrows = edge.get("arrows") or []

    if user_to_move(board, side):
        return {
            "valid": True,
            "fen": board.fen(),
            "finished": False,
            "user_to_move": True,
            "opponent_move_san": None,
            "expected_move_san": next_san,
            "acceptable_moves": [next_san],
            "move_index": len(played_san),
            "step_index": len(played_san),
            "comment": comment,
            "arrows": arrows,
            "branch_options": None,
        }

    try:
        board.push_san(next_san)
    except ValueError:
        return {"valid": False, "error": f"Invalid move: {next_san}"}

    after_path = played_san + [next_san]
    finished = len(after_path) >= len(target_path)
    return {
        "valid": True,
        "fen": board.fen(),
        "finished": finished,
        "user_to_move": user_to_move(board, side) if not finished else False,
        "opponent_move_san": next_san,
        "expected_move_san": None,
        "acceptable_moves": None,
        "move_index": len(after_path),
        "step_index": len(played_san),
        "comment": comment,
        "arrows": arrows,
        "branch_options": None,
    }


def compute_opening_state_from_tree(
    root: dict[str, Any],
    side: str,
    played_san: list[str],
    starting_fen: str | None = None,
    *,
    opponent_pick: str = "first",
) -> dict[str, Any]:
    if not validate_path(root, played_san):
        return {"valid": False, "error": "Move is not in your prep tree."}

    board, err = board_at_path(starting_fen, played_san)
    if err:
        return {"valid": False, "error": err}

    container, last_edge = node_after_path(root, played_san)
    assert container is not None
    children = container.get("children") or []

    if not children:
        return {
            "valid": True,
            "fen": board.fen(),
            "finished": True,
            "user_to_move": False,
            "opponent_move_san": None,
            "expected_move_san": None,
            "acceptable_moves": None,
            "move_index": len(played_san),
            "step_index": len(played_san),
            "comment": (last_edge.get("comment") if last_edge else None) or None,
            "arrows": (last_edge.get("arrows") if last_edge else []) or [],
            "branch_options": None,
        }

    comment = (last_edge.get("comment") if last_edge else None) or None
    arrows = (last_edge.get("arrows") if last_edge else []) or []
    acceptable = [c["san"] for c in children if c.get("san")]
    is_branch = len(acceptable) > 1

    if user_to_move(board, side):
        move_hint_comment = next(
            (str(c.get("comment") or "").strip() for c in children if c.get("comment")),
            "",
        )
        display_comment = move_hint_comment or comment
        return {
            "valid": True,
            "fen": board.fen(),
            "finished": False,
            "user_to_move": True,
            "opponent_move_san": None,
            "expected_move_san": acceptable[0],
            "acceptable_moves": acceptable,
            "move_index": len(played_san),
            "step_index": len(played_san),
            "comment": display_comment or None,
            "arrows": arrows,
            "branch_options": acceptable if is_branch else None,
        }

    if opponent_pick == "random" and len(acceptable) > 1:
        opp_san = random.choice(acceptable)
    else:
        opp_san = acceptable[0]

    try:
        board.push_san(opp_san)
    except ValueError:
        return {"valid": False, "error": f"Invalid opponent move: {opp_san}"}

    after_path = played_san + [opp_san]
    next_container, next_edge = node_after_path(root, after_path)
    assert next_container is not None
    next_children = next_container.get("children") or []
    next_comment = (next_edge.get("comment") if next_edge else None) or comment

    return {
        "valid": True,
        "fen": board.fen(),
        "finished": not next_children,
        "user_to_move": user_to_move(board, side),
        "opponent_move_san": opp_san,
        "expected_move_san": None,
        "acceptable_moves": None,
        "move_index": len(after_path),
        "step_index": len(played_san),
        "comment": next_comment,
        "arrows": (next_edge.get("arrows") if next_edge else []) or arrows,
        "branch_options": acceptable if is_branch else None,
    }
