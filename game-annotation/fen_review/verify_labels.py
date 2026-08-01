#!/usr/bin/env python3
"""
Semantic verifier: assert every FEN actually exhibits its labeled feature.

Legality alone is not enough (validate.py covers that). Here each case id maps to
a predicate computed with python-chess. Run this after any edit to positions.py.
"""

from __future__ import annotations

import sys

import chess

from positions import POSITIONS


# ----------------------------- helpers -----------------------------

def sq(name: str) -> int:
    return chess.parse_square(name)


def pawns_on_file(board: chess.Board, file_idx: int, color: bool) -> list[int]:
    return [s for s in board.pieces(chess.PAWN, color) if chess.square_file(s) == file_idx]


def pawn_squares(board: chess.Board, color: bool) -> set[int]:
    return set(board.pieces(chess.PAWN, color))


def is_passed(board: chess.Board, square: int, color: bool) -> bool:
    f = chess.square_file(square)
    r = chess.square_rank(square)
    enemy = board.pieces(chess.PAWN, not color)
    for es in enemy:
        ef, er = chess.square_file(es), chess.square_rank(es)
        if abs(ef - f) <= 1:
            if color == chess.WHITE and er > r:
                return False
            if color == chess.BLACK and er < r:
                return False
    return True


def is_isolated(board: chess.Board, square: int, color: bool) -> bool:
    f = chess.square_file(square)
    own = board.pieces(chess.PAWN, color)
    return not any(abs(chess.square_file(s) - f) == 1 for s in own if s != square)


def islands(board: chess.Board, color: bool) -> int:
    files = sorted({chess.square_file(s) for s in board.pieces(chess.PAWN, color)})
    if not files:
        return 0
    count = 1
    for a, b in zip(files, files[1:]):
        if b - a > 1:
            count += 1
    return count


def file_state(board: chess.Board, file_idx: int) -> str:
    w = pawns_on_file(board, file_idx, chess.WHITE)
    b = pawns_on_file(board, file_idx, chess.BLACK)
    if not w and not b:
        return "open"
    if not w and b:
        return "white_semi"
    if w and not b:
        return "black_semi"
    return "closed"


def material_diff(board: chess.Board) -> int:
    vals = {chess.PAWN: 100, chess.KNIGHT: 320, chess.BISHOP: 330,
            chess.ROOK: 500, chess.QUEEN: 900}
    total = 0
    for pt, v in vals.items():
        total += v * len(board.pieces(pt, chess.WHITE))
        total -= v * len(board.pieces(pt, chess.BLACK))
    return total


def defenders(board: chess.Board, square: int, color: bool) -> int:
    return len(board.attackers(color, square))


def attackers(board: chess.Board, square: int, color: bool) -> int:
    return len(board.attackers(color, square))


def piece_moves(board: chess.Board, square: int) -> int:
    return sum(1 for m in board.legal_moves if m.from_square == square)


def has_knight_fork(board: chess.Board) -> bool:
    mover = board.turn
    for mv in board.legal_moves:
        pc = board.piece_at(mv.from_square)
        if pc and pc.piece_type == chess.KNIGHT:
            board.push(mv)
            if board.is_check():
                atk = board.attacks(mv.to_square)
                if any((p := board.piece_at(s)) and p.color != mover
                       and p.piece_type in (chess.ROOK, chess.QUEEN) for s in atk):
                    board.pop()
                    return True
            board.pop()
    return False


def has_skewer(board: chess.Board) -> bool:
    mover = board.turn
    for mv in board.legal_moves:
        pc = board.piece_at(mv.from_square)
        if not pc or pc.piece_type not in (chess.ROOK, chess.BISHOP, chess.QUEEN):
            continue
        board.push(mv)
        if board.is_check() and mv.to_square in board.checkers():
            ksq = board.king(board.turn)
            step = lambda x: (x > 0) - (x < 0)
            sf = step(chess.square_file(ksq) - chess.square_file(mv.to_square))
            sr = step(chess.square_rank(ksq) - chess.square_rank(mv.to_square))
            f, r = chess.square_file(ksq) + sf, chess.square_rank(ksq) + sr
            while 0 <= f < 8 and 0 <= r < 8:
                s = chess.square(f, r)
                p = board.piece_at(s)
                if p:
                    if p.color != mover and p.piece_type in (chess.ROOK, chess.QUEEN):
                        board.pop()
                        return True
                    break
                f += sf
                r += sr
        board.pop()
    return False


def has_discovered_check(board: chess.Board) -> bool:
    for mv in board.legal_moves:
        board.push(mv)
        if board.is_check() and any(c != mv.to_square for c in board.checkers()):
            board.pop()
            return True
        board.pop()
    return False


def has_discovered_attack_on_queen(board: chess.Board) -> bool:
    mover = board.turn
    qs = [s for s in chess.SQUARES if (p := board.piece_at(s))
          and p.piece_type == chess.QUEEN and p.color != mover]
    if not qs:
        return False
    q = qs[0]
    before = board.is_attacked_by(mover, q)
    for mv in board.legal_moves:
        if mv.to_square == q:
            continue
        board.push(mv)
        after = board.is_attacked_by(mover, q)
        # attacker revealed must be a different piece than the one that moved
        revealed = after and mv.to_square not in board.attackers(mover, q)
        board.pop()
        if after and not before and revealed:
            return True
    return False


def count_checks(board: chess.Board) -> int:
    n = 0
    for mv in board.legal_moves:
        board.push(mv)
        if board.is_check():
            n += 1
        board.pop()
    return n


def bishops_same_color(board: chess.Board) -> bool:
    wb = list(board.pieces(chess.BISHOP, chess.WHITE))
    bb = list(board.pieces(chess.BISHOP, chess.BLACK))
    if len(wb) != 1 or len(bb) != 1:
        return False
    return (chess.square_file(wb[0]) + chess.square_rank(wb[0])) % 2 == \
           (chess.square_file(bb[0]) + chess.square_rank(bb[0])) % 2


def bishops_opposite_color(board: chess.Board) -> bool:
    wb = list(board.pieces(chess.BISHOP, chess.WHITE))
    bb = list(board.pieces(chess.BISHOP, chess.BLACK))
    if len(wb) != 1 or len(bb) != 1:
        return False
    return (chess.square_file(wb[0]) + chess.square_rank(wb[0])) % 2 != \
           (chess.square_file(bb[0]) + chess.square_rank(bb[0])) % 2


# ----------------------------- per-case checks -----------------------------
# Each returns (ok: bool, detail: str)

def C(board):  # noqa: E302 - shorthand table of lambdas below
    return board


CHECKS = {
    # §6
    "start": lambda b: (b.turn == chess.WHITE and b.legal_moves.count() == 20
                        and b.castling_rights == chess.BB_CORNERS, "20 legal moves, full castling"),
    "white_in_check": lambda b: (b.is_check() and b.turn == chess.WHITE, "white to move and in check"),
    "black_in_check": lambda b: (b.is_check() and b.turn == chess.BLACK, "black to move and in check"),
    "checkmate_back_rank": lambda b: (b.is_checkmate(), "checkmate on the board"),
    "stalemate_kp": lambda b: (b.is_stalemate(), "stalemate on the board"),
    "insufficient_material": lambda b: (b.is_insufficient_material(), "insufficient material"),
    "castling_rights_lost": lambda b: (b.castling_rights == 0, "no castling rights"),
    "en_passant_available": lambda b: (b.ep_square is not None
                                       and any(b.is_en_passant(m) for m in b.legal_moves),
                                       "legal en passant capture exists"),
    "halfmove_clock": lambda b: (b.halfmove_clock == 50, "halfmove clock == 50"),
    # §7
    "phase_opening": lambda b: (len(b.piece_map()) >= 30
                                and bool(b.pieces(chess.QUEEN, chess.WHITE)), "near-full material, queens on"),
    "phase_middlegame": lambda b: (bool(b.pieces(chess.QUEEN, chess.WHITE))
                                   and bool(b.pieces(chess.QUEEN, chess.BLACK))
                                   and 20 <= len(b.piece_map()) <= 32, "queens on, developed"),
    "phase_endgame_no_queens": lambda b: (not b.pieces(chess.QUEEN, chess.WHITE)
                                          and not b.pieces(chess.QUEEN, chess.BLACK), "no queens"),
    "phase_endgame_kp": lambda b: (len(b.piece_map()) - 2 == len(b.pieces(chess.PAWN, chess.WHITE))
                                   + len(b.pieces(chess.PAWN, chess.BLACK)), "only kings and pawns"),
    # §8
    "material_equal": lambda b: (material_diff(b) == 0, "material diff 0"),
    "material_up_queen": lambda b: (material_diff(b) == 900, "diff +900"),
    "material_up_pawn": lambda b: (material_diff(b) == 100, "diff +100"),
    "bishop_pair_white": lambda b: (len(b.pieces(chess.BISHOP, chess.WHITE)) == 2
                                    and len(b.pieces(chess.BISHOP, chess.BLACK)) < 2, "white has 2 bishops"),
    "opposite_bishops": lambda b: (bishops_opposite_color(b), "one bishop each, opposite colors"),
    "same_color_bishops": lambda b: (bishops_same_color(b), "one bishop each, same color"),
    "rook_vs_two_minors": lambda b: (len(b.pieces(chess.ROOK, chess.WHITE)) == 1
                                     and len(b.pieces(chess.KNIGHT, chess.BLACK))
                                     + len(b.pieces(chess.BISHOP, chess.BLACK)) == 2
                                     and not b.pieces(chess.ROOK, chess.BLACK), "R vs N+B"),
    "exchange_advantage": lambda b: (len(b.pieces(chess.ROOK, chess.WHITE)) == 1
                                     and not b.pieces(chess.ROOK, chess.BLACK)
                                     and len(b.pieces(chess.BISHOP, chess.BLACK))
                                     + len(b.pieces(chess.KNIGHT, chess.BLACK)) == 1, "R vs minor"),
    "queen_vs_rook": lambda b: (len(b.pieces(chess.QUEEN, chess.WHITE)) == 1
                                and len(b.pieces(chess.ROOK, chess.BLACK)) == 1
                                and not b.pieces(chess.QUEEN, chess.BLACK), "Q vs R"),
    # §9
    "undefended_rook": lambda b: (defenders(b, sq("h1"), chess.WHITE) == 0
                                  and b.piece_at(sq("h1")).piece_type == chess.ROOK, "Rh1 undefended"),
    "hanging_queen": lambda b: (b.piece_at(sq("d1")) and b.piece_at(sq("d1")).piece_type == chess.QUEEN
                                and attackers(b, sq("d1"), chess.WHITE) > 0
                                and defenders(b, sq("d1"), chess.BLACK) == 0, "Qd1 attacked, undefended"),
    "defended_piece": lambda b: (attackers(b, sq("e5"), chess.WHITE) > 0
                                 and defenders(b, sq("e5"), chess.BLACK) > 0, "Ne5 attacked and defended"),
    "absolute_pin": lambda b: (b.is_pinned(chess.BLACK, sq("e7")), "Ne7 pinned to king"),
    "relative_pin_queen": lambda b: (
        sq("d5") in b.attacks(sq("f3"))
        and not b.is_pinned(chess.BLACK, sq("d5"))
        and _relative_pin_behind(b, sq("f3"), sq("d5"), chess.QUEEN),
        "Bf3 pins Nd5 to the queen"),
    "pawn_attacks_knight": lambda b: (sq("d5") in b.attacks(sq("e4"))
                                      and b.piece_at(sq("d5")).piece_type == chess.KNIGHT, "e4 pawn hits Nd5"),
    "knight_attacks_rook": lambda b: (sq("d1") in b.attacks(sq("c3"))
                                      and b.piece_at(sq("d1")).piece_type == chess.ROOK, "Nc3 hits Rd1"),
    "bishop_attacks_queen": lambda b: (sq("h8") in b.attacks(sq("a1"))
                                       and b.piece_at(sq("h8")).piece_type == chess.QUEEN, "Ba1 hits Qh8"),
    "loose_bishop": lambda b: (b.piece_at(sq("c1")).piece_type == chess.BISHOP
                               and defenders(b, sq("c1"), chess.WHITE) == 0, "Bc1 undefended"),
    # §10
    "pawn_inventory": lambda b: (len(b.pieces(chess.PAWN, chess.WHITE)) >= 3
                                 and len(b.pieces(chess.PAWN, chess.BLACK)) >= 1, "pawns present both sides"),
    "doubled_pawns": lambda b: (len(pawns_on_file(b, 2, chess.WHITE)) == 2, "2 white pawns on c-file"),
    "tripled_pawns": lambda b: (len(pawns_on_file(b, 2, chess.BLACK)) == 3, "3 black pawns on c-file"),
    "isolated_d4": lambda b: (is_isolated(b, sq("d4"), chess.WHITE), "d4 isolated"),
    "isolated_h7": lambda b: (is_isolated(b, sq("h7"), chess.BLACK), "h7 isolated"),
    "two_pawn_islands": lambda b: (islands(b, chess.WHITE) == 2, "2 white islands"),
    "single_island": lambda b: (islands(b, chess.WHITE) == 1 and islands(b, chess.BLACK) == 1, "1 island each"),
    "passed_a5": lambda b: (is_passed(b, sq("a5"), chess.WHITE), "a5 passed"),
    "passed_h2": lambda b: (is_passed(b, sq("h2"), chess.BLACK), "h2 passed"),
    "connected_passed": lambda b: (is_passed(b, sq("a5"), chess.WHITE)
                                   and is_passed(b, sq("b5"), chess.WHITE), "a5+b5 both passed"),
    "supported_pawn": lambda b: (sq("d4") in b.attacks(sq("c3"))
                                 and b.piece_at(sq("c3")).piece_type == chess.PAWN, "c3 supports d4"),
    "pawn_chain": lambda b: (sq("d4") in b.attacks(sq("c3")) and sq("e5") in b.attacks(sq("d4")),
                             "c3->d4->e5 chain"),
    "qs_majority_white": lambda b: (
        sum(len(pawns_on_file(b, f, chess.WHITE)) for f in (0, 1, 2))
        > sum(len(pawns_on_file(b, f, chess.BLACK)) for f in (0, 1, 2)), "white qside majority"),
    "ks_majority_black": lambda b: (
        sum(len(pawns_on_file(b, f, chess.BLACK)) for f in (5, 6, 7))
        > sum(len(pawns_on_file(b, f, chess.WHITE)) for f in (5, 6, 7)), "black kside majority"),
    "open_center": lambda b: (file_state(b, 3) == "open" and file_state(b, 4) == "open", "d/e files open"),
    "closed_center": lambda b: (b.piece_at(sq("d5")) and b.piece_at(sq("e4"))
                                and b.piece_at(sq("d6")) and b.piece_at(sq("e5")), "locked d/e chains"),
    "center_tension": lambda b: (sq("e5") in b.attacks(sq("d4"))
                                 and b.piece_at(sq("e5")).color == chess.BLACK, "d4 can take e5"),
    "locked_french_center": lambda b: (b.piece_at(sq("d4")) and b.piece_at(sq("e5"))
                                       and b.piece_at(sq("d5")) and b.piece_at(sq("e6")), "French chains"),
    "backward_pawn_candidate": lambda b: (b.piece_at(sq("d3")) and b.piece_at(sq("d3")).piece_type == chess.PAWN
                                          and b.piece_at(sq("c4")) and b.piece_at(sq("e4"))
                                          and b.piece_at(sq("d4")), "d3 lags, blocked by d4"),
    "hanging_pawns": lambda b: (bool(b.piece_at(sq("c4"))) and bool(b.piece_at(sq("d4")))
                                and is_isolated(b, sq("c4"), chess.WHITE) is False
                                and len(b.pieces(chess.PAWN, chess.WHITE)) == 2, "c4+d4 duo, no other white pawns"),
    # §11
    "open_c_file": lambda b: (file_state(b, 2) == "open", "c-file open"),
    "semi_open_e_white": lambda b: (file_state(b, 4) == "white_semi", "e-file white-semi-open"),
    "semi_open_f_black": lambda b: (file_state(b, 5) == "black_semi", "f-file black-semi-open"),
    "open_and_semi": lambda b: (file_state(b, 4) == "open" and file_state(b, 2) == "white_semi",
                                "e open, c white-semi"),
    # §12
    "rook_on_open_file": lambda b: (b.piece_at(sq("c1")).piece_type == chess.ROOK
                                    and file_state(b, 2) == "open", "Rc1 on open file"),
    "rook_on_semi_open": lambda b: (b.piece_at(sq("c1")).piece_type == chess.ROOK
                                    and file_state(b, 2) == "white_semi", "Rc1 on semi-open file"),
    "rook_seventh": lambda b: (b.piece_at(sq("h7")).piece_type == chess.ROOK
                               and b.piece_at(sq("h7")).color == chess.WHITE, "white rook on 7th"),
    "rook_behind_passed": lambda b: (b.piece_at(sq("a4")).piece_type == chess.ROOK
                                     and is_passed(b, sq("a5"), chess.WHITE), "Ra4 behind a5 passer"),
    "connected_rooks": lambda b: (sq("h1") in b.attackers(chess.WHITE, sq("a1"))
                                  or sq("a1") in b.attackers(chess.WHITE, sq("h1")), "rooks defend each other"),
    "doubled_rooks": lambda b: (len([s for s in b.pieces(chess.ROOK, chess.WHITE)
                                     if chess.square_file(s) == 2]) == 2, "two white rooks on c-file"),
    "rook_trapped": lambda b: (b.piece_at(sq("a1")).piece_type == chess.ROOK
                               and sq("a2") not in [m.to_square for m in b.legal_moves
                                                    if m.from_square == sq("a1")], "Ra1 cannot advance"),
    # §13
    "king_g1_castled": lambda b: (b.king(chess.WHITE) == sq("g1"), "white king on g1"),
    "king_c1_queenside": lambda b: (b.king(chess.WHITE) == sq("c1"), "white king on c1"),
    "king_g8_black": lambda b: (b.king(chess.BLACK) == sq("g8"), "black king on g8"),
    "exposed_king": lambda b: (b.king(chess.WHITE) == sq("g1")
                               and file_state(b, 7) == "open"
                               and b.is_attacked_by(chess.BLACK, sq("h2")), "open h-file, h2 attacked"),
    "king_zone_attacks": lambda b: (b.is_attacked_by(chess.BLACK, sq("h2")), "black attacks h2 in king zone"),
    "pawn_cover_missing": lambda b: (b.king(chess.WHITE) == sq("g1")
                                     and not b.piece_at(sq("f2")) and not b.piece_at(sq("h2"))
                                     and bool(b.piece_at(sq("g2"))), "f2/h2 missing"),
    "uncastled_king": lambda b: (b.king(chess.WHITE) == sq("e1"), "white king on e1"),
    "central_king_mg": lambda b: (chess.square_file(b.king(chess.WHITE)) in (3, 4)
                                  and bool(b.pieces(chess.QUEEN, chess.WHITE)), "king central, queens on"),
    "open_file_near_king": lambda b: (b.king(chess.WHITE) == sq("g1")
                                      and file_state(b, 6) == "open", "g-file open by king"),
    "semi_open_g_near_king": lambda b: (b.king(chess.WHITE) == sq("g1")
                                        and file_state(b, 6) == "white_semi", "g-file white-semi by king"),
    "legal_checks_white": lambda b: (count_checks(b) >= 1 and not b.is_check(), "has a checking move"),
    "double_check": lambda b: (len(b.checkers()) == 2, "two checkers"),
    # §14
    "undeveloped_minors": lambda b: (b.piece_at(sq("b1")) and b.piece_at(sq("g1"))
                                     and b.piece_at(sq("c1")) and b.piece_at(sq("f1")), "minors home"),
    "developed_minors": lambda b: (b.piece_at(sq("c3")) and b.piece_at(sq("c3")).piece_type == chess.KNIGHT
                                   and b.piece_at(sq("f3")) and b.piece_at(sq("f3")).piece_type == chess.KNIGHT,
                                   "Nc3 and Nf3 developed"),
    "blocked_bishop": lambda b: (b.piece_at(sq("c1")).piece_type == chess.BISHOP
                                 and piece_moves(b, sq("c1")) == 0, "Bc1 has zero moves"),
    "castling_rights_intact": lambda b: (b.castling_rights == chess.BB_CORNERS, "all castling rights"),
    # §15
    "high_mobility_queen": lambda b: (piece_moves(b, sq("d4")) >= 15, "queen has >=15 moves"),
    "low_mobility_knight": lambda b: (b.piece_at(sq("a1")).piece_type == chess.KNIGHT
                                      and piece_moves(b, sq("a1")) <= 2, "knight <=2 moves"),
    "blocked_rook_mobility": lambda b: (b.piece_at(sq("a1")).piece_type == chess.ROOK
                                        and piece_moves(b, sq("a1")) == 0, "rook 0 moves"),
    # §16
    "knight_enemy_territory": lambda b: (b.piece_at(sq("d5")).piece_type == chess.KNIGHT
                                         and chess.square_rank(sq("d5")) >= 4, "knight in enemy half"),
    "bishop_long_diagonal": lambda b: (b.piece_at(sq("b2")).piece_type == chess.BISHOP
                                       and sq("h8") in b.attacks(sq("b2")), "bishop rakes a1-h8"),
    "queen_exposed": lambda b: (b.piece_at(sq("d5")).piece_type == chess.QUEEN
                                and defenders(b, sq("d5"), chess.WHITE) == 0, "queen central, undefended"),
    # §17
    "center_d4_occupied": lambda b: (b.piece_at(sq("d4")) and b.piece_at(sq("d4")).piece_type == chess.PAWN
                                     and b.piece_at(sq("d4")).color == chess.WHITE, "white pawn d4"),
    "center_knight_outpost": lambda b: (b.piece_at(sq("d5")).piece_type == chess.KNIGHT
                                        and sq("c7") in b.attacks(sq("d5"))
                                        and sq("e7") in b.attacks(sq("d5")), "Nd5 hits c7/e7"),
    # §18
    "white_space_advantage": lambda b: (len([s for s in b.pieces(chess.PAWN, chess.WHITE)
                                             if chess.square_rank(s) >= 4]) >= 2, ">=2 advanced white pawns"),
    "black_space_advantage": lambda b: (len([s for s in b.pieces(chess.PAWN, chess.BLACK)
                                             if chess.square_rank(s) <= 3]) >= 2, ">=2 advanced black pawns"),
    "cramped_white": lambda b: (all(chess.square_rank(s) <= 2 for s in b.pieces(chess.PAWN, chess.WHITE))
                                and len(b.pieces(chess.PAWN, chess.WHITE)) == 8, "all white pawns low"),
    # §19
    "mate_in_one": lambda b: (_has_mate_in_one(b), "a move delivers mate"),
    "capture_available": lambda b: (any(b.is_capture(m) for m in b.legal_moves), "a capture exists"),
    "promotion_available": lambda b: (any(m.promotion for m in b.legal_moves), "a promotion exists"),
    "discovered_check": lambda b: (has_discovered_check(b), "a discovered check exists"),
    # §20
    "white_many_checks": lambda b: (count_checks(b) >= 2, ">=2 checking moves"),
    "attack_on_queen": lambda b: (_attacks_enemy_queen(b), "white attacks black queen"),
    "loose_piece_attack": lambda b: (b.piece_at(sq("h5")) and b.piece_at(sq("h5")).piece_type == chess.ROOK
                                     and b.is_attacked_by(chess.WHITE, sq("h5"))
                                     and defenders(b, sq("h5"), chess.BLACK) == 0, "loose black rook attacked"),
    # §21
    "queen_bishop_battery": lambda b: (b.piece_at(sq("b2")).piece_type == chess.QUEEN
                                       and b.piece_at(sq("c3")).piece_type == chess.BISHOP, "Q behind B on diagonal"),
    "queen_rook_battery": lambda b: (b.piece_at(sq("a1")).piece_type == chess.ROOK
                                     and b.piece_at(sq("g1")).piece_type == chess.QUEEN, "R and Q on first rank"),
    "shared_target": lambda b: (attackers(b, sq("e7"), chess.WHITE) >= 2, ">=2 white attackers on e7"),
    "defended_knight": lambda b: (b.piece_at(sq("e5")).piece_type == chess.KNIGHT
                                  and defenders(b, sq("e5"), chess.BLACK) >= 2, "Ne5 defended twice"),
    # §22
    "fork_candidate": lambda b: (has_knight_fork(b), "a knight fork exists"),
    "skewer_candidate": lambda b: (has_skewer(b), "a skewer exists"),
    "discovered_attack": lambda b: (has_discovered_attack_on_queen(b), "discovered attack on queen"),
    # §23
    "iqp_shape": lambda b: (is_isolated(b, sq("d4"), chess.WHITE), "isolated d-pawn"),
    "carlsbad_shape": lambda b: (b.piece_at(sq("d4")) and b.piece_at(sq("c6")) and b.piece_at(sq("d5"))
                                 and not pawns_on_file(b, 2, chess.WHITE), "d4 vs c6/d5, no white c-pawn"),
    "stonewall_shape": lambda b: (b.piece_at(sq("d4")) and b.piece_at(sq("e3")) and b.piece_at(sq("f4")),
                                  "d4/e3/f4 triangle"),
    # edge
    "corner_king": lambda b: (b.king(chess.WHITE) in (sq("a1"), sq("h1"), sq("a8"), sq("h8"))
                              or b.king(chess.BLACK) in (sq("a1"), sq("h1"), sq("a8"), sq("h8")), "king in corner"),
    "baseline_start": lambda b: (b.fen().startswith("rnbqkbnr"), "standard start"),
    "promotion_race": lambda b: (any(m.promotion for m in b.legal_moves), "promotion next move"),
    "zugzwang_like": lambda b: (len(b.piece_map()) == 3
                                and len(b.pieces(chess.PAWN, chess.WHITE)) == 1, "K+P vs K"),
}


def _relative_pin_behind(board: chess.Board, bishop_sq: int, pinned_sq: int, behind_type: int) -> bool:
    """Bishop attacks pinned piece; removing it exposes an enemy piece of behind_type."""
    b2 = board.copy()
    b2.remove_piece_at(pinned_sq)
    for s in b2.attacks(bishop_sq):
        p = b2.piece_at(s)
        if p and p.piece_type == behind_type and p.color != board.piece_at(bishop_sq).color:
            return True
    return False


def _has_mate_in_one(board: chess.Board) -> bool:
    for mv in board.legal_moves:
        board.push(mv)
        mate = board.is_checkmate()
        board.pop()
        if mate:
            return True
    return False


def _attacks_enemy_queen(board: chess.Board) -> bool:
    mover = board.turn
    for s in chess.SQUARES:
        p = board.piece_at(s)
        if p and p.piece_type == chess.QUEEN and p.color != mover:
            if board.is_attacked_by(mover, s):
                return True
    return False


def verify_case(case) -> tuple[bool, str]:
    """Return (matches_label, detail) for a single case. Detail describes the asserted property."""
    check = CHECKS.get(case.id)
    if check is None:
        return False, "no semantic check defined"
    try:
        board = chess.Board(case.fen)
        ok, detail = check(board)
        return bool(ok), detail
    except Exception as exc:  # noqa: BLE001
        return False, f"exception: {exc}"


def main() -> int:
    passed = 0
    failures: list[str] = []
    missing: list[str] = []

    for case in POSITIONS:
        board = chess.Board(case.fen)
        check = CHECKS.get(case.id)
        if check is None:
            missing.append(case.id)
            continue
        try:
            ok, detail = check(board)
        except Exception as exc:  # noqa: BLE001
            ok, detail = False, f"exception: {exc}"
        if ok:
            passed += 1
        else:
            failures.append(f"  [{case.id}] {case.label}\n      FEN: {case.fen}\n      expected: {detail}")

    print(f"Semantic check: {passed}/{len(POSITIONS)} positions match their label")
    if missing:
        print(f"\nNO CHECK DEFINED for {len(missing)} ids: {', '.join(missing)}")
    if failures:
        print("\nLABEL MISMATCHES:")
        print("\n".join(failures))
        return 1
    if missing:
        return 1
    print("All positions verified against their labels.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
