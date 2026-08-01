"""Space, central tension, bad bishops, overextended pawns, exposed king."""

from __future__ import annotations

from typing import Any

import chess

from position_features.geometry import (
    file_char,
    pawn_squares,
    rank_num,
    square_name,
)
from position_features.king_safety import extract_king_side
from position_features.mobility import analyze_piece_mobility
from position_features.pawn_structure import supported_by
from position_features.phase import extract_game_phase


def _square_color(sq: int) -> int:
    return (chess.square_rank(sq) + chess.square_file(sq)) % 2


def is_bad_bishop(board: chess.Board, sq: int) -> bool:
    """
    Bad bishop: low mobility and several friendly pawns fixed on the bishop's
    square color (blocking its complex).
    """
    piece = board.piece_at(sq)
    if piece is None or piece.piece_type != chess.BISHOP:
        return False
    mob = analyze_piece_mobility(board, sq)
    if mob is None:
        return False
    if mob["mobility_count"] > 3:
        return False
    bcolor = _square_color(sq)
    friendly_pawns_same = 0
    for psq in board.pieces(chess.PAWN, piece.color):
        if _square_color(psq) == bcolor:
            friendly_pawns_same += 1
    return friendly_pawns_same >= 3


def central_tension(board: chess.Board) -> dict[str, Any]:
    """
    Central tension: opposing pawns that attack each other on/near the center
    (c–f files, ranks 3–6).
    """
    pairs: list[dict[str, str]] = []
    white = pawn_squares(board, chess.WHITE)
    black = pawn_squares(board, chess.BLACK)
    for w in white:
        wf, wr = file_char(w), rank_num(w)
        if wf not in "cdef" or wr < 3 or wr > 6:
            continue
        w_attacks = set()
        # white pawn attacks
        for df in (-1, 1):
            nf = ord(wf) + df
            nr = wr + 1
            if ord("a") <= nf <= ord("h") and 1 <= nr <= 8:
                w_attacks.add(f"{chr(nf)}{nr}")
        for b in black:
            if b in w_attacks:
                bf, br = file_char(b), rank_num(b)
                if bf in "cdef" and 3 <= br <= 6:
                    pairs.append({"white": w, "black": b})
    pairs.sort(key=lambda p: (p["white"], p["black"]))
    return {
        "present": len(pairs) > 0,
        "pawn_capture_pairs": pairs,
        "pair_count": len(pairs),
    }


def _controlled_enemy_half(board: chess.Board, color: bool) -> list[str]:
    """Squares in the enemy half attacked by this side (excluding own-occupied)."""
    out: list[str] = []
    for sq in chess.SQUARES:
        r = chess.square_rank(sq) + 1
        if color == chess.WHITE and r < 5:
            continue
        if color == chess.BLACK and r > 4:
            continue
        if not board.is_attacked_by(color, sq):
            continue
        occ = board.piece_at(sq)
        if occ and occ.color == color:
            continue
        out.append(square_name(sq))
    out.sort(key=lambda s: (rank_num(s), file_char(s)))
    return out


def _advanced_pawns(board: chess.Board, color: bool) -> list[str]:
    pawns = pawn_squares(board, color)
    if color == chess.WHITE:
        return [p for p in pawns if rank_num(p) >= 5]
    return [p for p in pawns if rank_num(p) <= 4]


def overextended_pawns(board: chess.Board, color: bool) -> list[dict[str, Any]]:
    """
    Overextended: pawn has crossed into advanced territory without pawn
    support, and is isolated and/or attacked (or deeper than the 4th/5th rank).
    """
    pawns = pawn_squares(board, color)
    out: list[dict[str, Any]] = []
    for sq in pawns:
        r = rank_num(sq)
        if color == chess.WHITE and r < 4:
            continue
        if color == chess.BLACK and r > 5:
            continue
        if supported_by(pawns, sq, color):
            continue
        sq_int = chess.parse_square(sq)
        attacked = board.is_attacked_by(not color, sq_int)
        files_with = {file_char(p) for p in pawns}
        f = file_char(sq)
        adj = set()
        if f > "a":
            adj.add(chr(ord(f) - 1))
        if f < "h":
            adj.add(chr(ord(f) + 1))
        isolated = not (adj & files_with)
        deep = (color == chess.WHITE and r >= 5) or (color == chess.BLACK and r <= 4)
        if not (attacked or isolated or deep):
            continue
        out.append(
            {
                "square": sq,
                "isolated": isolated,
                "attacked": attacked,
                "supported_by_pawn": False,
            }
        )
    out.sort(key=lambda d: (d["square"][1], d["square"][0]))
    return out


def _pieces_in_enemy_half(board: chess.Board, color: bool) -> list[str]:
    out: list[str] = []
    for sq in chess.SQUARES:
        piece = board.piece_at(sq)
        if piece is None or piece.color != color or piece.piece_type == chess.PAWN:
            continue
        if piece.piece_type == chess.KING:
            continue
        r = chess.square_rank(sq) + 1
        if color == chess.WHITE and r >= 5:
            out.append(square_name(sq))
        elif color == chess.BLACK and r <= 4:
            out.append(square_name(sq))
    out.sort(key=lambda s: (rank_num(s), file_char(s)))
    return out


def _occupied_enemy_half(board: chess.Board, color: bool) -> list[str]:
    """Friendly pieces/pawns sitting in the enemy half."""
    out: list[str] = []
    for sq in chess.SQUARES:
        piece = board.piece_at(sq)
        if piece is None or piece.color != color:
            continue
        r = chess.square_rank(sq) + 1
        if color == chess.WHITE and r >= 5:
            out.append(square_name(sq))
        elif color == chess.BLACK and r <= 4:
            out.append(square_name(sq))
    out.sort(key=lambda s: (rank_num(s), file_char(s)))
    return out


def extract_space(board: chess.Board) -> dict[str, Any]:
    white_ctrl = _controlled_enemy_half(board, chess.WHITE)
    black_ctrl = _controlled_enemy_half(board, chess.BLACK)
    white_adv = _advanced_pawns(board, chess.WHITE)
    black_adv = _advanced_pawns(board, chess.BLACK)
    white_pieces = _pieces_in_enemy_half(board, chess.WHITE)
    black_pieces = _pieces_in_enemy_half(board, chess.BLACK)
    white_occ = _occupied_enemy_half(board, chess.WHITE)
    black_occ = _occupied_enemy_half(board, chess.BLACK)
    # Occupation in the enemy half matters most; remote attacks are secondary.
    w_score = 4 * len(white_occ) + 2 * len(white_pieces) + len(white_ctrl)
    b_score = 4 * len(black_occ) + 2 * len(black_pieces) + len(black_ctrl)
    if w_score > b_score:
        advantage = "white"
    elif b_score > w_score:
        advantage = "black"
    else:
        advantage = None
    return {
        "white": {
            "controlled_enemy_half_squares": white_ctrl,
            "controlled_enemy_half_count": len(white_ctrl),
            "advanced_pawns": white_adv,
            "pieces_in_enemy_half": white_pieces,
            "occupied_enemy_half": white_occ,
        },
        "black": {
            "controlled_enemy_half_squares": black_ctrl,
            "controlled_enemy_half_count": len(black_ctrl),
            "advanced_pawns": black_adv,
            "pieces_in_enemy_half": black_pieces,
            "occupied_enemy_half": black_occ,
        },
        "advantage": advantage,
        "score_white": w_score,
        "score_black": b_score,
    }


def is_king_exposed(board: chess.Board, color: bool) -> bool:
    """
    Exposed king (evidence-based, not a score): broken/missing shield, or
    open file near king, or multiple enemy attackers into the king zone.
    """
    phase = extract_game_phase(board)["phase"]
    ks = extract_king_side(board, color, phase)
    cover = ks.get("pawn_cover") or {}
    missing = cover.get("missing") or []
    advanced = cover.get("advanced") or []
    if missing or any(
        abs(int(sq[1]) - (2 if color == chess.WHITE else 7)) > 1 for sq in advanced
    ):
        if ks.get("open_files_near_king") or ks.get("semi_open_files_near_king"):
            return True
        if len(ks.get("enemy_attackers") or []) >= 1:
            return True
    if len(ks.get("enemy_attackers") or []) >= 2:
        return True
    if ks.get("castled") == "uncastled" and ks.get("open_files_near_king"):
        return True
    # Uncastled king off back rank with attackers
    king_sq = ks.get("king_square")
    if king_sq and ks.get("castled") == "uncastled":
        back = 1 if color == chess.WHITE else 8
        if int(king_sq[1]) != back and ks.get("enemy_attackers"):
            return True
    return False


def extract_structure_extras(board: chess.Board) -> dict[str, Any]:
    bad_white: list[dict[str, Any]] = []
    bad_black: list[dict[str, Any]] = []
    for sq in chess.SQUARES:
        piece = board.piece_at(sq)
        if piece is None or piece.piece_type != chess.BISHOP:
            continue
        if is_bad_bishop(board, sq):
            entry = {
                "square": square_name(sq),
                "mobility_count": (analyze_piece_mobility(board, sq) or {}).get(
                    "mobility_count", 0
                ),
            }
            (bad_white if piece.color == chess.WHITE else bad_black).append(entry)
    for lst in (bad_white, bad_black):
        lst.sort(key=lambda d: d["square"])

    return {
        "central_tension": central_tension(board),
        "space": extract_space(board),
        "bad_bishops": {"white": bad_white, "black": bad_black},
        "overextended_pawns": {
            "white": overextended_pawns(board, chess.WHITE),
            "black": overextended_pawns(board, chess.BLACK),
        },
        "king_exposed": {
            "white": is_king_exposed(board, chess.WHITE),
            "black": is_king_exposed(board, chess.BLACK),
        },
    }
