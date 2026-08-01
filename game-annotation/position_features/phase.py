"""Game phase classifier (section 7) — deterministic, evidence-backed."""

from __future__ import annotations

from typing import Any

import chess

from position_features.material import non_pawn_material_cp

# Thresholds are explicit so tests can assert against them.
ENDGAME_NON_PAWN_CP = 2600  # roughly queen+rook+minor total for both sides
OPENING_FULLMOVE_MAX = 12


def extract_game_phase(board: chess.Board) -> dict[str, Any]:
    white_queen = bool(board.pieces(chess.QUEEN, chess.WHITE))
    black_queen = bool(board.pieces(chess.QUEEN, chess.BLACK))
    queens = int(white_queen) + int(black_queen)
    minors = (
        len(board.pieces(chess.KNIGHT, chess.WHITE))
        + len(board.pieces(chess.BISHOP, chess.WHITE))
        + len(board.pieces(chess.KNIGHT, chess.BLACK))
        + len(board.pieces(chess.BISHOP, chess.BLACK))
    )
    rooks = len(board.pieces(chess.ROOK, chess.WHITE)) + len(
        board.pieces(chess.ROOK, chess.BLACK)
    )
    npm = non_pawn_material_cp(board)
    fullmove = board.fullmove_number

    evidence: list[str] = []

    # Endgame gates
    both_queens_gone = queens == 0
    low_material = npm < ENDGAME_NON_PAWN_CP
    few_pieces = (minors + rooks) <= 4 and queens <= 1

    if both_queens_gone:
        evidence.append("both queens are absent")
    if low_material:
        evidence.append(f"non-pawn material is {npm}cp (below {ENDGAME_NON_PAWN_CP})")
    if few_pieces and not both_queens_gone:
        evidence.append(
            f"only {rooks} rook(s) and {minors} minor piece(s) remain with {queens} queen(s)"
        )

    if both_queens_gone or low_material or (few_pieces and queens <= 1 and npm < 3200):
        phase = "endgame"
        if not evidence:
            evidence.append("simplified piece count indicates endgame")
        return {"phase": phase, "evidence": evidence}

    # Opening: early, queens present, many minors, castling rights often remain
    undeveloped_minors = 0
    home = {
        chess.WHITE: {chess.KNIGHT: ("b1", "g1"), chess.BISHOP: ("c1", "f1")},
        chess.BLACK: {chess.KNIGHT: ("b8", "g8"), chess.BISHOP: ("c8", "f8")},
    }
    for color, types in home.items():
        for ptype, squares in types.items():
            for sq in squares:
                piece = board.piece_at(chess.parse_square(sq))
                if piece and piece.piece_type == ptype and piece.color == color:
                    undeveloped_minors += 1

    opening_like = (
        fullmove <= OPENING_FULLMOVE_MAX
        and queens == 2
        and minors >= 6
        and undeveloped_minors >= 2
    )
    if opening_like:
        evidence = [
            f"fullmove number is {fullmove}",
            f"{minors} minor pieces remain",
            "both queens remain",
            f"{undeveloped_minors} minors still on home squares",
        ]
        return {"phase": "opening", "evidence": evidence}

    evidence = [
        f"fullmove number is {fullmove}",
        f"{minors} minor pieces remain",
        f"{queens} queen(s) remain",
        f"non-pawn material is {npm}cp",
    ]
    return {"phase": "middlegame", "evidence": evidence}
