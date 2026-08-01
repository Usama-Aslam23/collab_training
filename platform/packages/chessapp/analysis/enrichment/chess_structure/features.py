"""
Structural feature extraction from a chess position.

Derived only from pawn placement (and board geometry), not move order or opening names.
"""

from __future__ import annotations

from typing import Any

import chess

from chessapp.analysis.enrichment.chess_structure.pawn import (
    CENTER_FILES,
    FILES,
    KINGSIDE_FILES,
    QUEENSIDE_FILES,
    adjacent_files,
    file_char,
    isolani_d_pawn,
    pawn_squares,
    pawns_by_file,
    rank_num,
)

# Square directly in front of a pawn (may be off-board for rank 8/1).
def _square_in_front(color: bool, sq: str) -> str | None:
    r = rank_num(sq) + (1 if color == chess.WHITE else -1)
    if r < 1 or r > 8:
        return None
    return f"{file_char(sq)}{r}"


def _has_friendly_on_files(pawns: list[str], files: set[str]) -> bool:
    return any(file_char(p) in files for p in pawns)


def _isolated_pawns(pawns: list[str]) -> list[str]:
    files_with_pawns = {file_char(p) for p in pawns}
    isolated: list[str] = []
    for sq in pawns:
        if not (set(adjacent_files(file_char(sq))) & files_with_pawns):
            isolated.append(sq)
    return sorted(isolated, key=lambda s: (rank_num(s), file_char(s)))


def _doubled_pawns(pawns: list[str]) -> list[str]:
    by_file = pawns_by_file(pawns)
    doubled: list[str] = []
    for _file, sqs in by_file.items():
        if len(sqs) > 1:
            doubled.extend(sqs)
    return sorted(doubled, key=lambda s: (file_char(s), rank_num(s)))


def _open_and_semi_open(
    white_pawns: list[str],
    black_pawns: list[str],
) -> tuple[list[str], list[str], list[str]]:
    white_files = {file_char(p) for p in white_pawns}
    black_files = {file_char(p) for p in black_pawns}
    open_files: list[str] = []
    semi_white: list[str] = []
    semi_black: list[str] = []
    for f in FILES:
        w, b = f in white_files, f in black_files
        if not w and not b:
            open_files.append(f)
        elif w and not b:
            semi_black.append(f)
        elif b and not w:
            semi_white.append(f)
    return open_files, semi_white, semi_black


def _enemy_pawn_blocks_promotion(
    board: chess.Board,
    sq: str,
    color: bool,
) -> bool:
    """True if an enemy pawn can stop this pawn from queening (same/adjacent files ahead)."""
    enemy = not color
    f_idx = FILES.index(file_char(sq))
    pawn_rank = rank_num(sq)
    for df in (-1, 0, 1):
        fi = f_idx + df
        if fi < 0 or fi > 7:
            continue
        for sq_int in chess.SQUARES:
            piece = board.piece_at(sq_int)
            if not piece or piece.piece_type != chess.PAWN or piece.color != enemy:
                continue
            if chess.square_file(sq_int) != fi:
                continue
            er = chess.square_rank(sq_int) + 1
            if color == chess.WHITE:
                if er > pawn_rank:
                    return True
            elif er < pawn_rank:
                return True
    return False


def _passed_pawns(board: chess.Board, pawns: list[str], color: bool) -> list[str]:
    """Passed pawns; an Isolani (IQP) on d is never counted as passed."""
    iqp_sq = isolani_d_pawn(pawns, color)
    passed: list[str] = []
    for sq in pawns:
        if sq == iqp_sq:
            continue
        if not _enemy_pawn_blocks_promotion(board, sq, color):
            passed.append(sq)
    return sorted(passed, key=lambda s: (rank_num(s), file_char(s)))


def _friendly_pawn_behind_on_same_file(
    pawns: list[str],
    sq: str,
    color: bool,
) -> bool:
    """Any friendly pawn on the same file closer to that side's back rank than sq."""
    tf, tr = file_char(sq), rank_num(sq)
    for p in pawns:
        if p == sq:
            continue
        pf, pr = file_char(p), rank_num(p)
        if pf != tf:
            continue
        if color == chess.WHITE and pr < tr:
            return True
        if color == chess.BLACK and pr > tr:
            return True
    return False


def _defended_by_friendly_pawn(pawns: list[str], target_sq: str, color: bool) -> bool:
    """Friendly pawn on the same file or an adjacent file directly behind target_sq."""
    tf, tr = file_char(target_sq), rank_num(target_sq)
    rear_rank = tr - 1 if color == chess.WHITE else tr + 1
    if rear_rank < 1 or rear_rank > 8:
        return False
    for p in pawns:
        pf, pr = file_char(p), rank_num(p)
        if pr != rear_rank:
            continue
        if pf == tf or abs(ord(pf) - ord(tf)) == 1:
            return True
    return False


def _pawn_attack_squares(sq: str, color: bool) -> list[str]:
    """Squares this pawn attacks (forward-diagonal captures)."""
    f, r = file_char(sq), rank_num(sq)
    attack_rank = r + 1 if color == chess.WHITE else r - 1
    if attack_rank < 1 or attack_rank > 8:
        return []
    fi = FILES.index(f)
    out: list[str] = []
    for df in (fi - 1, fi + 1):
        if 0 <= df < 8:
            out.append(f"{FILES[df]}{attack_rank}")
    return out


def _enemy_pawn_blocks_safe_push(
    enemy_pawns: list[str],
    sq: str,
    color: bool,
    *,
    enemy_color: bool,
) -> bool:
    """
    Unsafe one-step push: the push square is occupied by an enemy pawn, or any
    enemy pawn attacks that square (e.g. White c5 attacks b6, blocking ...b7-b6).
    """
    front = _square_in_front(color, sq)
    if front is None:
        return False
    if front in enemy_pawns:
        return True
    for ep in enemy_pawns:
        if front in _pawn_attack_squares(ep, enemy_color):
            return True
    return False


def _backward_pawns(board: chess.Board, pawns: list[str], color: bool) -> list[str]:
    """
    Backward pawn: not isolated; no friendly pawn on the same file behind; not
    defended by a pawn; cannot safely push (push square occupied or attacked).
    """
    enemy_color = not color
    enemy_pawns = pawn_squares(board, enemy_color)
    isolated = set(_isolated_pawns(pawns))
    backward: list[str] = []
    for sq in pawns:
        if sq in isolated:
            continue
        if _friendly_pawn_behind_on_same_file(pawns, sq, color):
            continue
        if _square_in_front(color, sq) is None:
            continue
        if _defended_by_friendly_pawn(pawns, sq, color):
            continue
        if not _enemy_pawn_blocks_safe_push(
            enemy_pawns, sq, color, enemy_color=enemy_color
        ):
            continue
        backward.append(sq)
    return sorted(backward, key=lambda s: (rank_num(s), file_char(s)))


def _pawn_supports(supporter: str, supported: str, color: bool) -> bool:
    sf, sr = file_char(supporter), rank_num(supporter)
    df, dr = file_char(supported), rank_num(supported)
    if abs(ord(sf) - ord(df)) != 1:
        return False
    if color == chess.WHITE:
        return sr == dr - 1
    return sr == dr + 1


def _pawn_chains(pawns: list[str], color: bool) -> list[str]:
    """
    Maximal diagonal chains as 'base-advanced' strings (e.g. 'c4-d5').
    Each pawn appears in at most one chain string (longest chain through it).
    """
    if not pawns:
        return []
    by_adv = sorted(pawns, key=lambda s: (-rank_num(s) if color == chess.WHITE else rank_num(s)))
    used: set[str] = set()
    chains: list[str] = []

    for start in by_adv:
        if start in used:
            continue
        chain = [start]
        used.add(start)
        changed = True
        while changed:
            changed = False
            tip = chain[-1]
            for cand in pawns:
                if cand in used:
                    continue
                if _pawn_supports(cand, tip, color):
                    chain.append(cand)
                    used.add(cand)
                    changed = True
                    break
            base = chain[0]
            for cand in pawns:
                if cand in used:
                    continue
                if _pawn_supports(base, cand, color):
                    chain.insert(0, cand)
                    used.add(cand)
                    changed = True
                    break
        if len(chain) >= 2:
            chains.append("-".join(chain))
        elif len(chain) == 1:
            # Single pawn with a supporter below counts as 2-square chain
            only = chain[0]
            for cand in pawns:
                if cand == only:
                    continue
                if _pawn_supports(only, cand, color) or _pawn_supports(cand, only, color):
                    pair = sorted([only, cand], key=lambda s: rank_num(s))
                    label = "-".join(pair)
                    if label not in chains:
                        chains.append(label)
                    used.add(cand)
                    break
    return sorted(chains)


def _pawn_islands(pawns: list[str]) -> list[list[str]]:
    """Connected components of files that contain at least one pawn."""
    occupied = sorted({file_char(p) for p in pawns}, key=FILES.index)
    if not occupied:
        return []
    islands: list[list[str]] = []
    current = [occupied[0]]
    for f in occupied[1:]:
        if FILES.index(f) - FILES.index(current[-1]) == 1:
            current.append(f)
        else:
            islands.append(current)
            current = [f]
    islands.append(current)
    by_file = pawns_by_file(pawns)
    return [[sq for f in island for sq in by_file[f]] for island in islands]


def _center_locked(white_pawns: list[str], black_pawns: list[str]) -> bool:
    """
    Central pawns mutually blockade: each side has a pawn on d or e and
    opposing pawns prevent both sides from pushing through the center.
    """
    white_center = [p for p in white_pawns if file_char(p) in CENTER_FILES]
    black_center = [p for p in black_pawns if file_char(p) in CENTER_FILES]
    if not white_center or not black_center:
        return False
    # Typical lock: white d4+e5 vs black d5+e5, or d4/d5 head-on with e-file fixed
    white_ranks = {file_char(p): rank_num(p) for p in white_center}
    black_ranks = {file_char(p): rank_num(p) for p in black_center}
    if "d" in white_ranks and "d" in black_ranks:
        if abs(white_ranks["d"] - black_ranks["d"]) == 1:
            return True
    if "e" in white_ranks and "e" in black_ranks:
        if abs(white_ranks["e"] - black_ranks["e"]) == 1:
            return True
    # French wedge: e5 white vs d5 black (no e pawn for black)
    if white_ranks.get("e") == 5 and black_ranks.get("d") == 5:
        return True
    # KID lock: d5 white vs e5 black
    if white_ranks.get("d") == 5 and black_ranks.get("e") == 5:
        return True
    return False


def _pawn_majorities(
    white_pawns: list[str],
    black_pawns: list[str],
) -> dict[str, Any]:
    def wing_counts(pawns: list[str], wing: frozenset[str]) -> tuple[int, int]:
        w = sum(1 for p in pawns if file_char(p) in wing)
        return w

    def majority_label(white_n: int, black_n: int) -> str | None:
        if white_n > black_n:
            return "white"
        if black_n > white_n:
            return "black"
        return None

    qs_w = wing_counts(white_pawns, QUEENSIDE_FILES)
    qs_b = wing_counts(black_pawns, QUEENSIDE_FILES)
    ks_w = wing_counts(white_pawns, KINGSIDE_FILES)
    ks_b = wing_counts(black_pawns, KINGSIDE_FILES)

    return {
        "queenside": {
            "white": qs_w,
            "black": qs_b,
            "majority": majority_label(qs_w, qs_b),
        },
        "kingside": {
            "white": ks_w,
            "black": ks_b,
            "majority": majority_label(ks_w, ks_b),
        },
    }


def _hanging_pawn_pairs(pawns: list[str], color: bool) -> list[str]:
    """
    Classic hanging pawns: advanced adjacent pair (usually c+d) with no friendly
    pawns on the neighboring outside files (b and e for a c-d pair).
    """
    by_file = pawns_by_file(pawns)
    pairs: list[str] = []
    min_rank = 4 if color == chess.WHITE else 5
    for f1, f2 in (("c", "d"), ("d", "e")):
        if f1 not in by_file or f2 not in by_file:
            continue
        p1 = max(by_file[f1], key=rank_num)
        p2 = max(by_file[f2], key=rank_num)
        if rank_num(p1) < min_rank or rank_num(p2) < min_rank:
            continue
        outside_left = chr(ord(f1) - 1)
        outside_right = chr(ord(f2) + 1)
        if outside_left in by_file or outside_right in by_file:
            continue
        pairs.append(f"{p1}-{p2}")
    return pairs


def extract_position_features(
    board_or_fen: chess.Board | str,
) -> dict[str, Any]:
    """
    Extract pawn-structure features from a position.

    Returns a JSON-serializable dict (structural layer only).
    """
    board = board_or_fen if isinstance(board_or_fen, chess.Board) else chess.Board(board_or_fen)

    white_pawns = pawn_squares(board, chess.WHITE)
    black_pawns = pawn_squares(board, chess.BLACK)

    open_files, semi_open_white, semi_open_black = _open_and_semi_open(white_pawns, black_pawns)

    features: dict[str, Any] = {
        "fen": board.fen(),
        "white_pawns": white_pawns,
        "black_pawns": black_pawns,
        "isolated_pawns_white": _isolated_pawns(white_pawns),
        "isolated_pawns_black": _isolated_pawns(black_pawns),
        "doubled_pawns_white": _doubled_pawns(white_pawns),
        "doubled_pawns_black": _doubled_pawns(black_pawns),
        "pawn_chains_white": _pawn_chains(white_pawns, chess.WHITE),
        "pawn_chains_black": _pawn_chains(black_pawns, chess.BLACK),
        "open_files": open_files,
        "semi_open_white": semi_open_white,
        "semi_open_black": semi_open_black,
        "passed_pawns_white": _passed_pawns(board, white_pawns, chess.WHITE),
        "passed_pawns_black": _passed_pawns(board, black_pawns, chess.BLACK),
        "backward_pawns_white": _backward_pawns(board, white_pawns, chess.WHITE),
        "backward_pawns_black": _backward_pawns(board, black_pawns, chess.BLACK),
        "pawn_islands_white": _pawn_islands(white_pawns),
        "pawn_islands_black": _pawn_islands(black_pawns),
        "hanging_pawn_pairs_white": _hanging_pawn_pairs(white_pawns, chess.WHITE),
        "hanging_pawn_pairs_black": _hanging_pawn_pairs(black_pawns, chess.BLACK),
        "center_locked": _center_locked(white_pawns, black_pawns),
        "pawn_majorities": _pawn_majorities(white_pawns, black_pawns),
    }
    return features
