"""Development features (doc.md §14) — FEN facts + optional move history."""

from __future__ import annotations

from typing import Any

import chess

from position_features.geometry import COLOR_NAME, square_name
from position_features.rook_activity import connected_rooks

HOME_MINORS = {
    chess.WHITE: {
        chess.KNIGHT: ("b1", "g1"),
        chess.BISHOP: ("c1", "f1"),
    },
    chess.BLACK: {
        chess.KNIGHT: ("b8", "g8"),
        chess.BISHOP: ("c8", "f8"),
    },
}

HOME_PAWNS_CENTRAL = {
    chess.WHITE: ("d2", "e2"),
    chess.BLACK: ("d7", "e7"),
}

MAJOR_HOME = {
    chess.WHITE: ("a1", "d1", "e1", "h1"),
    chess.BLACK: ("a8", "d8", "e8", "h8"),
}

EARLY_QUEEN_PLY_MAX = 10
EARLY_ROOK_PLY_MAX = 12


def _fen_side(board: chess.Board, color: bool) -> dict[str, Any]:
    home = HOME_MINORS[color]
    undeveloped: list[str] = []
    vacated: list[str] = []
    for ptype, squares in home.items():
        for sq in squares:
            piece = board.piece_at(chess.parse_square(sq))
            if piece and piece.piece_type == ptype and piece.color == color:
                undeveloped.append(sq)
            else:
                vacated.append(sq)

    king_sq = board.king(color)
    king_square = square_name(king_sq) if king_sq is not None else None

    blocked_bishops: list[str] = []
    for sq in board.pieces(chess.BISHOP, color):
        b = board.copy(stack=False)
        if b.turn != color:
            b.turn = color
            b.ep_square = None
        if not any(m.from_square == sq for m in b.legal_moves):
            blocked_bishops.append(square_name(sq))

    unmoved_central = [
        sq
        for sq in HOME_PAWNS_CENTRAL[color]
        if (p := board.piece_at(chess.parse_square(sq)))
        and p.piece_type == chess.PAWN
        and p.color == color
    ]

    return {
        "undeveloped_minors_on_home": undeveloped,
        "home_minors_vacated": vacated,
        "king_square": king_square,
        "king_in_center": bool(king_square and king_square[0] in "de"),
        "castling_rights": {
            "kingside": board.has_kingside_castling_rights(color),
            "queenside": board.has_queenside_castling_rights(color),
        },
        "connected_rooks": connected_rooks(board, color),
        "blocked_bishops": blocked_bishops,
        "unmoved_central_pawns": unmoved_central,
    }


def extract_development_from_fen(board: chess.Board) -> dict[str, Any]:
    return {
        COLOR_NAME[chess.WHITE]: _fen_side(board, chess.WHITE),
        COLOR_NAME[chess.BLACK]: _fen_side(board, chess.BLACK),
        "history_based": None,
    }


def _parse_push(board: chess.Board, mv: str) -> chess.Move:
    try:
        move = board.parse_san(mv)
    except ValueError:
        move = chess.Move.from_uci(mv)
    board.push(move)
    return move


def extract_development_from_history(moves: list[str]) -> dict[str, Any] | None:
    """Replay SAN/UCI from the start. Returns None if replay fails."""
    try:
        board = chess.Board()
        origin_of: dict[int, int] = {
            sq: sq for sq in chess.SQUARES if board.piece_at(sq)
        }
        first_moved: dict[str, int] = {}
        move_counts: dict[str, int] = {}

        early_queen = {chess.WHITE: 0, chess.BLACK: 0}
        early_rook = {chess.WHITE: 0, chess.BLACK: 0}
        castling_ply: dict[bool, int | None] = {chess.WHITE: None, chess.BLACK: None}
        lost_castling = {
            chess.WHITE: {"kingside": None, "queenside": None},
            chess.BLACK: {"kingside": None, "queenside": None},
        }
        prev_rights = {
            c: (
                board.has_kingside_castling_rights(c),
                board.has_queenside_castling_rights(c),
            )
            for c in (chess.WHITE, chess.BLACK)
        }

        developed_minors: dict[bool, list[str]] = {chess.WHITE: [], chess.BLACK: []}
        minor_origins: set[int] = set()
        for color, types in HOME_MINORS.items():
            for _ptype, sqs in types.items():
                for s in sqs:
                    minor_origins.add(chess.parse_square(s))

        for ply_idx, mv in enumerate(moves, start=1):
            color = board.turn
            # Detect castling before push
            try:
                pending = board.parse_san(mv)
            except ValueError:
                pending = chess.Move.from_uci(mv)
            is_castle = board.is_castling(pending)

            piece_before = board.piece_at(pending.from_square)
            _parse_push(board, mv)
            last = board.peek()
            piece = board.piece_at(last.to_square)
            if piece is None:
                continue

            origin = origin_of.pop(last.from_square, last.from_square)
            origin_of[last.to_square] = origin
            origin_name = square_name(origin)

            move_counts[origin_name] = move_counts.get(origin_name, 0) + 1
            if origin_name not in first_moved:
                first_moved[origin_name] = ply_idx
                if (
                    origin in minor_origins
                    and piece_before
                    and piece_before.piece_type in (chess.KNIGHT, chess.BISHOP)
                ):
                    developed_minors[color].append(
                        f"{origin_name}->{square_name(last.to_square)}"
                    )

            if piece.piece_type == chess.QUEEN and ply_idx <= EARLY_QUEEN_PLY_MAX:
                early_queen[color] += 1
            if piece.piece_type == chess.ROOK and ply_idx <= EARLY_ROOK_PLY_MAX:
                early_rook[color] += 1
            if is_castle and castling_ply[color] is None:
                castling_ply[color] = ply_idx

            for c in (chess.WHITE, chess.BLACK):
                ks = board.has_kingside_castling_rights(c)
                qs = board.has_queenside_castling_rights(c)
                pks, pqs = prev_rights[c]
                if pks and not ks and lost_castling[c]["kingside"] is None:
                    lost_castling[c]["kingside"] = ply_idx
                if pqs and not qs and lost_castling[c]["queenside"] is None:
                    lost_castling[c]["queenside"] = ply_idx
                prev_rights[c] = (ks, qs)

        repeated: dict[bool, list[dict[str, Any]]] = {
            chess.WHITE: [],
            chess.BLACK: [],
        }
        for origin_name, count in move_counts.items():
            if count < 2:
                continue
            origin_sq = chess.parse_square(origin_name)
            if origin_sq not in minor_origins:
                continue
            for color, types in HOME_MINORS.items():
                for _ptype, sqs in types.items():
                    if origin_name in sqs:
                        repeated[color].append(
                            {
                                "origin": origin_name,
                                "times_moved": count,
                                "first_ply": first_moved.get(origin_name),
                            }
                        )

        def side_hist(color: bool) -> dict[str, Any]:
            undeveloped: list[str] = []
            for ptype, sqs in HOME_MINORS[color].items():
                for sq in sqs:
                    if sq in first_moved:
                        continue
                    piece = board.piece_at(chess.parse_square(sq))
                    if piece and piece.piece_type == ptype and piece.color == color:
                        undeveloped.append(sq)
            tracked = set(HOME_MINORS[color][chess.KNIGHT] + HOME_MINORS[color][chess.BISHOP])
            tracked |= set(MAJOR_HOME[color])
            return {
                "developed_minors": developed_minors[color],
                "undeveloped_minors": undeveloped,
                "castled": castling_ply[color] is not None,
                "castling_ply": castling_ply[color],
                "early_queen_moves": early_queen[color],
                "early_rook_moves": early_rook[color],
                "repeated_minor_moves": repeated[color],
                "lost_castling_rights_ply": lost_castling[color],
                "first_moved_ply": {k: v for k, v in first_moved.items() if k in tracked},
            }

        return {
            "white": side_hist(chess.WHITE),
            "black": side_hist(chess.BLACK),
            "plies_replayed": len(moves),
        }
    except (ValueError, chess.IllegalMoveError, chess.AmbiguousMoveError):
        return None


def extract_development(
    board: chess.Board,
    move_history: list[str] | None = None,
) -> dict[str, Any]:
    fen_part = extract_development_from_fen(board)
    if move_history:
        fen_part["history_based"] = extract_development_from_history(move_history)
    return fen_part
