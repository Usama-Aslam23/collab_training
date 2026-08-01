"""King safety evidence (section 13) — facts only, no safety score."""

from __future__ import annotations

from typing import Any

import chess

from position_features.geometry import (
    PIECE_NAME,
    adjacent_files,
    file_char,
    king_zone,
    pawn_squares,
    square_name,
)
from position_features.pawn_structure import open_and_semi_open_files
from position_features.phase import extract_game_phase

# Expected castled pawn shields
KINGSIDE_COVER = {
    chess.WHITE: ["f2", "g2", "h2"],
    chess.BLACK: ["f7", "g7", "h7"],
}
QUEENSIDE_COVER = {
    chess.WHITE: ["a2", "b2", "c2"],
    chess.BLACK: ["a7", "b7", "c7"],
}


def infer_castled(king_sq: str, color: bool) -> str:
    """Position-based castling inference only (not history)."""
    if color == chess.WHITE:
        if king_sq == "g1":
            return "kingside"
        if king_sq == "c1":
            return "queenside"
    else:
        if king_sq == "g8":
            return "kingside"
        if king_sq == "c8":
            return "queenside"
    return "uncastled"


def _pawn_cover_castled(board: chess.Board, color: bool, castled: str) -> dict[str, Any]:
    if castled == "kingside":
        expected = list(KINGSIDE_COVER[color])
    elif castled == "queenside":
        expected = list(QUEENSIDE_COVER[color])
    else:
        return _pawn_cover_uncastled(board, color)

    friendly = set(pawn_squares(board, color))
    present = [sq for sq in expected if sq in friendly]
    missing = [sq for sq in expected if sq not in friendly]

    # Advanced: same file as expected cover but further forward than home shield rank.
    home_rank = 2 if color == chess.WHITE else 7
    advanced: list[str] = []
    for sq in friendly:
        if file_char(sq) not in {file_char(e) for e in expected}:
            continue
        r = int(sq[1])
        if color == chess.WHITE and r > home_rank:
            advanced.append(sq)
        elif color == chess.BLACK and r < home_rank:
            advanced.append(sq)
    advanced.sort()

    return {
        "expected": expected,
        "present": present,
        "missing": missing,
        "advanced": advanced,
    }


def _pawn_cover_uncastled(board: chess.Board, color: bool) -> dict[str, Any]:
    king_sq = square_name(board.king(color))
    zone = set(king_zone(king_sq))
    friendly = pawn_squares(board, color)
    in_zone = [sq for sq in friendly if sq in zone]

    # One rank in front of the king
    kf, kr = file_char(king_sq), int(king_sq[1])
    front_rank = kr + (1 if color == chess.WHITE else -1)
    in_front: list[str] = []
    if 1 <= front_rank <= 8:
        for sq in friendly:
            if int(sq[1]) == front_rank and abs(ord(file_char(sq)) - ord(kf)) <= 1:
                in_front.append(sq)
    in_front.sort()

    return {
        "expected": [],
        "present": sorted(in_zone),
        "missing": [],
        "advanced": [],
        "pawns_in_king_zone": sorted(in_zone),
        "pawns_one_rank_in_front": in_front,
    }


def files_near_king(
    king_sq: str, white_pawns: list[str], black_pawns: list[str]
) -> dict[str, list[str]]:
    kf = file_char(king_sq)
    near = [kf, *adjacent_files(kf)]
    all_files = open_and_semi_open_files(white_pawns, black_pawns)
    return {
        "open_files_near_king": [f for f in all_files["open"] if f in near],
        "white_semi_open_files_near_king": [
            f for f in all_files["white_semi_open"] if f in near
        ],
        "black_semi_open_files_near_king": [
            f for f in all_files["black_semi_open"] if f in near
        ],
    }


def is_central_king(king_sq: str, board: chess.Board, phase: str) -> bool:
    if file_char(king_sq) not in ("d", "e"):
        return False
    if phase == "endgame":
        return False
    queens_remain = bool(
        board.pieces(chess.QUEEN, chess.WHITE) or board.pieces(chess.QUEEN, chess.BLACK)
    )
    return queens_remain


def legal_checks_for_side(board: chess.Board, color: bool) -> list[str]:
    """
    Legal checking moves for `color`, without mutating caller's turn permanently.
    Uses a board copy; if needed, flips turn so `color` is to move.
    """
    b = board.copy(stack=False)
    if b.turn != color:
        # Flip turn safely: clear EP (invalid when turn flips artificially) and
        # generate checks only when the board is consistent.
        b.turn = color
        b.ep_square = None
    checks: list[str] = []
    for move in b.legal_moves:
        if b.gives_check(move):
            checks.append(b.san(move))
    checks.sort()
    return checks


def extract_king_side(board: chess.Board, color: bool, phase: str) -> dict[str, Any]:
    king_sq_int = board.king(color)
    if king_sq_int is None:
        return {"king_square": None, "evidence": ["king missing from board"]}

    king_sq = square_name(king_sq_int)
    castled = infer_castled(king_sq, color)
    zone = king_zone(king_sq)
    enemy = not color

    attacked_zone: list[str] = []
    enemy_attacker_squares: set[int] = set()
    for zsq in zone:
        z_int = chess.parse_square(zsq)
        attackers = board.attackers(enemy, z_int)
        if attackers:
            attacked_zone.append(zsq)
            enemy_attacker_squares |= set(attackers)
    attacked_zone.sort(key=lambda s: (s[1], s[0]))

    enemy_attackers = [
        {
            "square": square_name(sq),
            "piece": PIECE_NAME[board.piece_at(sq).piece_type],  # type: ignore[union-attr]
        }
        for sq in sorted(enemy_attacker_squares)
    ]
    enemy_attackers.sort(key=lambda r: (r["square"][1], r["square"][0]))

    # Friendly defenders of king-zone squares (pieces that attack any zone square)
    defender_squares: set[int] = set()
    for zsq in zone:
        defender_squares |= set(board.attackers(color, chess.parse_square(zsq)))
    # Exclude the king itself from "defenders of zone"
    defender_squares.discard(king_sq_int)
    friendly_defenders = [
        {
            "square": square_name(sq),
            "piece": PIECE_NAME[board.piece_at(sq).piece_type],  # type: ignore[union-attr]
        }
        for sq in sorted(defender_squares)
        if board.piece_at(sq) is not None
    ]
    friendly_defenders.sort(key=lambda r: (r["square"][1], r["square"][0]))

    white_pawns = pawn_squares(board, chess.WHITE)
    black_pawns = pawn_squares(board, chess.BLACK)
    near = files_near_king(king_sq, white_pawns, black_pawns)

    central = is_central_king(king_sq, board, phase)
    checks_against = legal_checks_for_side(board, enemy)

    # Semi-open near king relative to the defending side
    if color == chess.WHITE:
        semi_near = near["white_semi_open_files_near_king"]
    else:
        semi_near = near["black_semi_open_files_near_king"]

    return {
        "king_square": king_sq,
        "castled": castled,
        "king_zone": zone,
        "attacked_zone_squares": attacked_zone,
        "enemy_attackers": enemy_attackers,
        "friendly_zone_defenders": friendly_defenders,
        "pawn_cover": _pawn_cover_castled(board, color, castled),
        "open_files_near_king": near["open_files_near_king"],
        "semi_open_files_near_king": semi_near,
        "central_king": central,
        "legal_checks_against": checks_against,
        "legal_checks_against_count": len(checks_against),
    }


def extract_king_safety(board: chess.Board) -> dict[str, Any]:
    phase = extract_game_phase(board)["phase"]
    return {
        "white": extract_king_side(board, chess.WHITE, phase),
        "black": extract_king_side(board, chess.BLACK, phase),
    }
