"""
Game phase boundaries: opening, middlegame, endgame.

Pawns are excluded from all piece-count heuristics.

Opening — starts at move 1 (ply 0) and lasts until middlegame triggers.

Middlegame — first ply where either:
  - The position is adequately complex and both sides have enough development, or
  - Four or more minor/major pieces have left the board (two “sets” traded — useful in open games).

Endgame — fewer than seven minor/major pieces on the board (queens, rooks, bishops, knights only).
"""

from __future__ import annotations

from typing import Any

import chess

from chessapp.analysis.services.game_insights.move_numbers import move_number_to_ply, ply_to_move_number

# Per side at start: 2N, 2B, 2R, 1Q (kings and pawns not counted)
STARTING_MINOR_MAJOR = 14
ENDGAME_MINOR_MAJOR_MAX = 6  # endgame when count < 7
MIDGAME_CAPTURED_MINOR_MAJOR = 4  # two exchanges of minor/major
MIN_PLY_FOR_COMPLEXITY = 8


def count_minor_major(board: chess.Board) -> int:
    """Queens, rooks, bishops, knights on the board (no pawns)."""
    n = 0
    for piece_type in (chess.QUEEN, chess.ROOK, chess.BISHOP, chess.KNIGHT):
        n += len(board.pieces(piece_type, chess.WHITE))
        n += len(board.pieces(piece_type, chess.BLACK))
    return n


def minor_major_captured(board: chess.Board) -> int:
    return STARTING_MINOR_MAJOR - count_minor_major(board)


def _side_developed(board: chess.Board, color: chess.Color) -> bool:
    """At least two minor pieces are off the back rank, or the king has castled."""
    king_sq = board.king(color)
    if king_sq is None:
        return False
    if color == chess.WHITE and chess.square_rank(king_sq) != 0:
        return True
    if color == chess.BLACK and chess.square_rank(king_sq) != 7:
        return True

    back_rank = 0 if color == chess.WHITE else 7
    minors_on_back = 0
    for piece_type in (chess.KNIGHT, chess.BISHOP):
        for sq in board.pieces(piece_type, color):
            if chess.square_rank(sq) == back_rank:
                minors_on_back += 1
    # Four minors start on the back rank; ≤2 still there ⇒ ≥2 developed
    return minors_on_back <= 2


def _is_complex(board: chess.Board, ply: int) -> bool:
    """Position has left the tame opening setup (still experimental)."""
    if ply < MIN_PLY_FOR_COMPLEXITY:
        return False
    mm = count_minor_major(board)
    if mm < ENDGAME_MINOR_MAJOR_MAX + 1:
        return False
    captured = minor_major_captured(board)
    queens_on = bool(board.pieces(chess.QUEEN, chess.WHITE)) and bool(
        board.pieces(chess.QUEEN, chess.BLACK)
    )
    if queens_on and mm >= 10:
        return True
    if captured >= 2 and ply >= 10:
        return True
    return False


def _is_middlegame(board: chess.Board, ply: int) -> bool:
    if count_minor_major(board) < ENDGAME_MINOR_MAJOR_MAX + 1:
        return False
    if minor_major_captured(board) >= MIDGAME_CAPTURED_MINOR_MAJOR:
        return True
    if _is_complex(board, ply) and _side_developed(board, chess.WHITE) and _side_developed(
        board, chess.BLACK
    ):
        return True
    return False


def _is_endgame(board: chess.Board) -> bool:
    return count_minor_major(board) < ENDGAME_MINOR_MAJOR_MAX + 1


def _phase_at_board(board: chess.Board, ply: int) -> str:
    if _is_endgame(board):
        return "endgame"
    if _is_middlegame(board, ply):
        return "middlegame"
    return "opening"


def eval_cp_at_move(
    positions: list[dict[str, Any]],
    move_number: int | None,
    *,
    after_full_move: bool = True,
) -> int | None:
    """Engine eval (white POV) at a full-move boundary."""
    if move_number is None or int(move_number) < 1:
        return None
    target_ply = move_number_to_ply(int(move_number), after_full_move=after_full_move)
    for p in positions:
        if int(p.get("ply_number") or 0) == target_ply:
            cp = p.get("eval_cp")
            return int(cp) if cp is not None else None
    return None


def eval_cp_at_opening_end(
    positions: list[dict[str, Any]],
    opening_end_move: int,
) -> int | None:
    """Engine eval (white POV) at the end of the opening phase."""
    return eval_cp_at_move(positions, opening_end_move, after_full_move=True)


def phase_boundary_evals(
    positions: list[dict[str, Any]],
    phases: dict[str, Any],
) -> dict[str, int | None]:
    """White POV evals at opening end, middlegame start, and endgame start."""
    opening_end_move = phases.get("opening_end_move")
    mg_start = phases.get("middlegame_start_move")
    eg_start = phases.get("endgame_start_move")
    return {
        "opening_end_cp_white": eval_cp_at_move(
            positions,
            int(opening_end_move) if opening_end_move is not None else None,
            after_full_move=True,
        ),
        "middlegame_start_cp_white": eval_cp_at_move(
            positions,
            int(mg_start) if mg_start is not None else None,
            after_full_move=False,
        ),
        "endgame_start_cp_white": eval_cp_at_move(
            positions,
            int(eg_start) if eg_start is not None else None,
            after_full_move=False,
        ),
    }


def opening_standing_from_eval(
    eval_cp_white: int | None,
    user_color: str | None,
    *,
    equal_threshold_cp: int = 30,
) -> str | None:
    """User POV standing at a boundary: equal | better | worse."""
    if eval_cp_white is None or user_color not in ("white", "black"):
        return None
    user_cp = int(eval_cp_white) if user_color == "white" else -int(eval_cp_white)
    if abs(user_cp) <= equal_threshold_cp:
        return "equal"
    return "better" if user_cp > 0 else "worse"


def compute_phases(positions: list[dict[str, Any]]) -> dict[str, Any]:
    """
    Walk the game in ply order and build non-overlapping phase segments.
    """
    if not positions:
        return {
            "opening_end_move": 1,
            "opening_end_ply": 0,
            "middlegame_start_move": 2,
            "endgame_start_move": None,
            "segments": [],
        }

    max_ply = max(int(p.get("ply_number") or 0) for p in positions)
    phase_by_ply: dict[int, str] = {}

    for p in positions:
        ply = int(p.get("ply_number") or 0)
        fen = (p.get("fen") or "").strip()
        if not fen:
            phase_by_ply[ply] = "opening"
            continue
        try:
            board = chess.Board(fen)
        except ValueError:
            phase_by_ply[ply] = "opening"
            continue
        phase_by_ply[ply] = _phase_at_board(board, ply)

    segments: list[dict[str, Any]] = []
    current = phase_by_ply.get(0, "opening")
    seg_start = 0

    for ply in range(1, max_ply + 1):
        phase = phase_by_ply.get(ply, current)
        if phase != current:
            segments.append({"phase": current, "from_ply": seg_start, "to_ply": ply - 1})
            current = phase
            seg_start = ply
    segments.append({"phase": current, "from_ply": seg_start, "to_ply": max_ply})

    opening_end_ply = 0
    endgame_start_ply: int | None = None
    for seg in segments:
        if seg["phase"] == "opening":
            opening_end_ply = int(seg["to_ply"])
        if seg["phase"] == "endgame" and endgame_start_ply is None:
            endgame_start_ply = int(seg["from_ply"])

    move_segments: list[dict[str, Any]] = []
    for seg in segments:
        from_ply = int(seg["from_ply"])
        to_ply = int(seg["to_ply"])
        from_move = ply_to_move_number(from_ply) or 1
        to_move = ply_to_move_number(to_ply) or from_move
        move_segments.append(
            {"phase": seg["phase"], "from_move": from_move, "to_move": to_move}
        )

    opening_end_move = ply_to_move_number(opening_end_ply) or 1
    middlegame_start_move: int | None = None
    for seg in move_segments:
        if seg["phase"] == "middlegame":
            middlegame_start_move = int(seg["from_move"])
            break
    if middlegame_start_move is None and opening_end_move > 0:
        middlegame_start_move = opening_end_move + 1
    elif middlegame_start_move is not None and middlegame_start_move <= opening_end_move:
        middlegame_start_move = opening_end_move + 1

    return {
        "opening_end_move": opening_end_move,
        "opening_end_ply": opening_end_ply,
        "middlegame_start_move": middlegame_start_move,
        "endgame_start_move": ply_to_move_number(endgame_start_ply) if endgame_start_ply else None,
        "segments": move_segments,
    }


def phase_at_ply(phases: dict[str, Any], ply: int) -> str:
    move = ply_to_move_number(ply)
    if move is None:
        return "opening"
    for seg in phases.get("segments") or []:
        if int(seg["from_move"]) <= move <= int(seg["to_move"]):
            return str(seg["phase"])
    return "middlegame"
