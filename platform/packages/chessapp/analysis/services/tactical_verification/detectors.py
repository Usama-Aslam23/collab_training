"""
Motif detection across PV position transitions (not static single-board only).

Each detector inspects (board_before, board_after, move) for one ply in the PV.
"""
from __future__ import annotations

import chess

from chessapp.analysis.services.tactical_verification.types import RawMotifHit

PIECE_CP = {
    chess.PAWN: 100,
    chess.KNIGHT: 320,
    chess.BISHOP: 330,
    chess.ROOK: 500,
    chess.QUEEN: 900,
    chess.KING: 0,
}

_ROOK_DIRS = ((1, 0), (-1, 0), (0, 1), (0, -1))
_BISHOP_DIRS = ((1, 1), (1, -1), (-1, 1), (-1, -1))


def _piece_value(p: chess.Piece | None) -> int:
    if p is None:
        return 0
    return PIECE_CP.get(p.piece_type, 0)


def _material_white_minus_black(b: chess.Board) -> int:
    s = 0
    for sq in chess.SQUARES:
        p = b.piece_at(sq)
        if p is None:
            continue
        v = _piece_value(p)
        s += v if p.color == chess.WHITE else -v
    return s


def material_delta_cp(before: chess.Board, after: chess.Board) -> int:
    return _material_white_minus_black(after) - _material_white_minus_black(before)


def _count_checks(board: chess.Board) -> int:
    if not board.is_check():
        return 0
    ksq = board.king(board.turn)
    if ksq is None:
        return 0
    return len(board.attackers(not board.turn, ksq))


def _ray_squares(board: chess.Board, start: chess.Square, df: int, dr: int) -> list[chess.Square]:
    """Squares from start along (df, dr) until edge."""
    out: list[chess.Square] = []
    f, r = chess.square_file(start), chess.square_rank(start)
    nf, nr = f + df, r + dr
    while 0 <= nf < 8 and 0 <= nr < 8:
        sq = chess.square(nf, nr)
        out.append(sq)
        nf += df
        nr += dr
    return out


def _skewer_at_square(board: chess.Board, from_sq: chess.Square, my_color: chess.Color) -> bool:
    opp = not my_color
    pc = board.piece_at(from_sq)
    if pc is None or pc.color != my_color:
        return False
    dirs = _ROOK_DIRS if pc.piece_type == chess.ROOK else _BISHOP_DIRS if pc.piece_type == chess.BISHOP else _ROOK_DIRS + _BISHOP_DIRS if pc.piece_type == chess.QUEEN else ()
    for df, dr in dirs:
        seen: list[tuple[chess.Square, chess.Piece]] = []
        for sq in _ray_squares(board, from_sq, df, dr):
            p2 = board.piece_at(sq)
            if p2 is None:
                continue
            if p2.color == my_color:
                break
            seen.append((sq, p2))
            if len(seen) >= 2:
                (_, p_near), (_, p_far) = seen[0], seen[1]
                if _piece_value(p_far) > _piece_value(p_near) and p_near.piece_type != chess.KING:
                    return True
                break
    return False


def _xray_at_square(board: chess.Board, from_sq: chess.Square, my_color: chess.Color) -> bool:
    pc = board.piece_at(from_sq)
    if pc is None or pc.piece_type not in (chess.ROOK, chess.BISHOP, chess.QUEEN):
        return False
    opp = not my_color
    dirs = _ROOK_DIRS + _BISHOP_DIRS if pc.piece_type == chess.QUEEN else (
        _ROOK_DIRS if pc.piece_type == chess.ROOK else _BISHOP_DIRS
    )
    for df, dr in dirs:
        enemy_seen = 0
        for sq in _ray_squares(board, from_sq, df, dr):
            p2 = board.piece_at(sq)
            if p2 is None:
                continue
            if p2.color == my_color:
                break
            enemy_seen += 1
            if enemy_seen >= 2:
                return True
    return False


def detect_transition(
    bprev: chess.Board,
    bnext: chess.Board,
    move: chess.Move,
    step_index: int,
) -> list[RawMotifHit]:
    hits: list[RawMotifHit] = []
    mover = bprev.turn
    opp = not mover

    if bnext.is_checkmate():
        hits.append(RawMotifHit("mate", 1, step_index))

    if move.promotion:
        hits.append(RawMotifHit("promotion", 1, step_index))

    if bprev.is_en_passant(move):
        hits.append(RawMotifHit("enPassant", 2, step_index))

    to_sq = move.to_square
    pc = bnext.piece_at(to_sq)
    if pc is not None:
        attacked_valuable = 0
        for sq in chess.SQUARES:
            piece = bnext.piece_at(sq)
            if piece is None or piece.color == pc.color:
                continue
            if bnext.is_attacked_by(pc.color, sq):
                if piece.piece_type == chess.KING or _piece_value(piece) >= 300:
                    attacked_valuable += 1
        if attacked_valuable >= 2:
            hits.append(RawMotifHit("fork", 1, step_index))

    for sq in chess.SQUARES:
        piece = bnext.piece_at(sq)
        if piece and piece.color == opp and bnext.is_pinned(opp, sq):
            hits.append(RawMotifHit("pin", 1, step_index))
            break

    if pc and _skewer_at_square(bnext, to_sq, pc.color):
        hits.append(RawMotifHit("skewer", 1, step_index))

    if bprev.is_capture(move):
        cap = bprev.piece_at(move.to_square)
        if cap and _piece_value(cap) >= 200:
            hits.append(RawMotifHit("hangingPiece", 1, step_index))

    for sq in chess.SQUARES:
        piece = bnext.piece_at(sq)
        if piece is None or piece.color != opp:
            continue
        if bnext.is_attacked_by(mover, sq) and not bnext.is_attacked_by(opp, sq):
            if _piece_value(piece) >= 300:
                hits.append(RawMotifHit("hangingPiece", 1, step_index))
                break

    if _count_checks(bnext) >= 2:
        hits.append(RawMotifHit("doubleCheck", 2, step_index))

    if not bprev.is_check() and bnext.is_check() and not bprev.gives_check(move):
        hits.append(RawMotifHit("discoveredCheck", 2, step_index))
        hits.append(RawMotifHit("discoveredAttack", 2, step_index))
    elif not bprev.gives_check(move):
        # General discovered-attack heuristic: after the move, a *new* attack appears
        # from mover onto a valuable enemy piece, and that attack did not exist before.
        for sq in chess.SQUARES:
            target = bnext.piece_at(sq)
            if target is None or target.color != opp:
                continue
            if target.piece_type != chess.KING and _piece_value(target) < 300:
                continue
            if bnext.is_attacked_by(mover, sq) and not bprev.is_attacked_by(mover, sq):
                hits.append(RawMotifHit("discoveredAttack", 2, step_index))
                break

    if bprev.is_capture(move):
        victims_sq = move.to_square
        for sq in chess.SQUARES:
            piece = bnext.piece_at(sq)
            if piece is None or piece.color != opp:
                continue
            if sq == victims_sq:
                continue
            if bprev.is_attacked_by(mover, sq) and bprev.is_attacked_by(opp, sq):
                if victims_sq in bprev.attackers(opp, sq):
                    hits.append(RawMotifHit("capturingDefender", 2, step_index))
                    break

    for sq in chess.SQUARES:
        piece = bnext.piece_at(sq)
        if piece is None or piece.color != opp:
            continue
        if bnext.is_check():
            break
        if bnext.is_pinned(opp, sq):
            continue
        legal = len(list(bnext.generate_legal_moves(from_mask=chess.BB_SQUARES[sq])))
        if legal <= 2 and bnext.is_attacked_by(mover, sq) and _piece_value(piece) >= 300:
            hits.append(RawMotifHit("trappedPiece", 2, step_index))
            break

    if pc and _xray_at_square(bnext, to_sq, pc.color):
        hits.append(RawMotifHit("xRayAttack", 2, step_index))

    md = material_delta_cp(bprev, bnext)
    side_sign = 1 if mover == chess.WHITE else -1
    perspective_md = md * side_sign
    if perspective_md <= -200:
        hits.append(RawMotifHit("sacrifice", 3, step_index))
    if perspective_md <= -100 and abs(md) >= 100:
        hits.append(RawMotifHit("deflection", 3, step_index))
        hits.append(RawMotifHit("attraction", 3, step_index))
        hits.append(RawMotifHit("clearance", 3, step_index))
        hits.append(RawMotifHit("interference", 3, step_index))

    if bprev.is_capture(move) and bprev.gives_check(move):
        hits.append(RawMotifHit("intermezzo", 3, step_index))

    return hits


def detect_across_sequence(boards: list[chess.Board], pv_moves: list[chess.Move]) -> list[RawMotifHit]:
    all_hits: list[RawMotifHit] = []
    for i, move in enumerate(pv_moves):
        if i + 1 >= len(boards):
            break
        bprev = boards[i]
        bnext = boards[i + 1]
        if bprev.piece_at(move.from_square) is None:
            break
        if move not in bprev.legal_moves:
            break
        all_hits.extend(detect_transition(bprev, bnext, move, i))
    return all_hits
