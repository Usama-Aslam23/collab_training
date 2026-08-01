"""Pawn structure and open/semi-open files (sections 10–11)."""

from __future__ import annotations

from typing import Any

import chess

from position_features.geometry import (
    CENTER_FILES,
    FILES,
    KINGSIDE_FILES,
    QUEENSIDE_FILES,
    adjacent_files,
    file_char,
    pawn_squares,
    pawns_by_file,
    rank_num,
    square_in_front,
)


def isolated_pawns(pawns: list[str]) -> list[str]:
    files_with = {file_char(p) for p in pawns}
    isolated = [
        sq for sq in pawns if not (set(adjacent_files(file_char(sq))) & files_with)
    ]
    return sorted(isolated, key=lambda s: (rank_num(s), file_char(s)))


def doubled_pawn_groups(pawns: list[str]) -> list[dict[str, Any]]:
    """Files with 2+ friendly pawns."""
    groups: list[dict[str, Any]] = []
    for f, sqs in pawns_by_file(pawns).items():
        if len(sqs) >= 2:
            groups.append({"file": f, "count": len(sqs), "squares": sqs})
    groups.sort(key=lambda g: g["file"])
    return groups


def doubled_pawn_squares(pawns: list[str]) -> list[str]:
    out: list[str] = []
    for g in doubled_pawn_groups(pawns):
        out.extend(g["squares"])
    return sorted(out, key=lambda s: (file_char(s), rank_num(s)))


def enemy_pawn_blocks_promotion(board: chess.Board, sq: str, color: bool) -> bool:
    """True if an enemy pawn exists on same/adjacent file ahead of sq."""
    enemy = not color
    f_idx = FILES.index(file_char(sq))
    pawn_rank = rank_num(sq)
    for df in (-1, 0, 1):
        fi = f_idx + df
        if fi < 0 or fi > 7:
            continue
        for sq_int in board.pieces(chess.PAWN, enemy):
            if chess.square_file(sq_int) != fi:
                continue
            er = chess.square_rank(sq_int) + 1
            if color == chess.WHITE and er > pawn_rank:
                return True
            if color == chess.BLACK and er < pawn_rank:
                return True
    return False


def passed_pawns(board: chess.Board, pawns: list[str], color: bool) -> list[dict[str, Any]]:
    """Passed pawns with distance to promotion (doc §10.6)."""
    promo_rank = 8 if color == chess.WHITE else 1
    result: list[dict[str, Any]] = []
    for sq in pawns:
        if enemy_pawn_blocks_promotion(board, sq, color):
            continue
        dist = abs(promo_rank - rank_num(sq))
        result.append(
            {
                "square": sq,
                "side": "white" if color == chess.WHITE else "black",
                "distance_to_promotion": dist,
            }
        )
    result.sort(key=lambda r: (rank_num(r["square"]), file_char(r["square"])))
    return result


def connected_passed_pawns(passed: list[dict[str, Any]]) -> list[list[str]]:
    """Adjacent-file passed pawns tagged as connected pairs/groups."""
    squares = [p["square"] for p in passed]
    if len(squares) < 2:
        return []
    by_file = {file_char(s): s for s in squares}
    files_sorted = sorted(by_file, key=FILES.index)
    groups: list[list[str]] = []
    current = [by_file[files_sorted[0]]]
    for f in files_sorted[1:]:
        prev = file_char(current[-1])
        if FILES.index(f) - FILES.index(prev) == 1:
            current.append(by_file[f])
        else:
            if len(current) >= 2:
                groups.append(current)
            current = [by_file[f]]
    if len(current) >= 2:
        groups.append(current)
    return groups


def supported_by(pawns: list[str], sq: str, color: bool) -> list[str]:
    """Friendly pawns that attack (support) this pawn's square."""
    supporters: list[str] = []
    for cand in pawns:
        if cand == sq:
            continue
        if _pawn_supports(cand, sq, color):
            supporters.append(cand)
    return sorted(supporters, key=lambda s: (rank_num(s), file_char(s)))


def _pawn_supports(supporter: str, supported: str, color: bool) -> bool:
    sf, sr = file_char(supporter), rank_num(supporter)
    df, dr = file_char(supported), rank_num(supported)
    if abs(ord(sf) - ord(df)) != 1:
        return False
    if color == chess.WHITE:
        return sr == dr - 1
    return sr == dr + 1


def pawn_chains(pawns: list[str], color: bool) -> list[dict[str, Any]]:
    """Support relationships per pawn that has at least one supporter."""
    chains: list[dict[str, Any]] = []
    for sq in pawns:
        supporters = supported_by(pawns, sq, color)
        if supporters:
            chains.append({"pawn": sq, "supported_by": supporters})
    chains.sort(key=lambda c: (rank_num(c["pawn"]), file_char(c["pawn"])))
    return chains


def pawn_islands(pawns: list[str]) -> dict[str, Any]:
    occupied = sorted({file_char(p) for p in pawns}, key=FILES.index)
    if not occupied:
        return {"count": 0, "islands": []}
    islands: list[list[str]] = []
    current = [occupied[0]]
    for f in occupied[1:]:
        if FILES.index(f) - FILES.index(current[-1]) == 1:
            current.append(f)
        else:
            islands.append(current)
            current = [f]
    islands.append(current)
    return {"count": len(islands), "islands": islands}


def center_state(white_pawns: list[str], black_pawns: list[str]) -> dict[str, Any]:
    """Open / closed / semi-open / locked / none for d/e files."""
    w_center = [p for p in white_pawns if file_char(p) in CENTER_FILES]
    b_center = [p for p in black_pawns if file_char(p) in CENTER_FILES]
    w_files = {file_char(p) for p in w_center}
    b_files = {file_char(p) for p in b_center}
    occupied_files = w_files | b_files

    if not occupied_files:
        return {"state": "no_central_pawns", "locked": False, "evidence": ["no pawns on d/e"]}

    locked = _center_locked(white_pawns, black_pawns)
    if locked:
        return {
            "state": "closed_center",
            "locked": True,
            "evidence": ["central pawns form a lock on d/e"],
        }

    # Both d and e empty of one color's pawns but occupied somehow → semi-open
    if occupied_files == CENTER_FILES and (not w_files or not b_files):
        return {
            "state": "semi_open_center",
            "locked": False,
            "evidence": ["only one side has central pawns"],
        }
    if occupied_files == CENTER_FILES:
        return {
            "state": "semi_open_center",
            "locked": False,
            "evidence": ["central pawns present without a mutual lock"],
        }
    if not (w_files & b_files) and len(occupied_files) == 1:
        return {
            "state": "semi_open_center",
            "locked": False,
            "evidence": [f"only {next(iter(occupied_files))}-file has central pawns"],
        }
    # Both d and e completely empty of pawns already handled; remaining = open-ish
    if not occupied_files:
        return {"state": "open_center", "locked": False, "evidence": ["d and e clear"]}
    return {
        "state": "semi_open_center",
        "locked": False,
        "evidence": [f"central files occupied: {sorted(occupied_files)}"],
    }


def _center_locked(white_pawns: list[str], black_pawns: list[str]) -> bool:
    white_center = [p for p in white_pawns if file_char(p) in CENTER_FILES]
    black_center = [p for p in black_pawns if file_char(p) in CENTER_FILES]
    if not white_center or not black_center:
        return False
    white_ranks = {file_char(p): rank_num(p) for p in white_center}
    black_ranks = {file_char(p): rank_num(p) for p in black_center}
    if "d" in white_ranks and "d" in black_ranks:
        if abs(white_ranks["d"] - black_ranks["d"]) == 1:
            return True
    if "e" in white_ranks and "e" in black_ranks:
        if abs(white_ranks["e"] - black_ranks["e"]) == 1:
            return True
    if white_ranks.get("e") == 5 and black_ranks.get("d") == 5:
        return True
    if white_ranks.get("d") == 5 and black_ranks.get("e") == 5:
        return True
    return False


def pawn_majorities(white_pawns: list[str], black_pawns: list[str]) -> dict[str, Any]:
    def count(pawns: list[str], wing: frozenset[str]) -> int:
        return sum(1 for p in pawns if file_char(p) in wing)

    def majority(w: int, b: int) -> str | None:
        if w > b:
            return "white"
        if b > w:
            return "black"
        return None

    qs_w, qs_b = count(white_pawns, QUEENSIDE_FILES), count(black_pawns, QUEENSIDE_FILES)
    ks_w, ks_b = count(white_pawns, KINGSIDE_FILES), count(black_pawns, KINGSIDE_FILES)
    c_w, c_b = count(white_pawns, CENTER_FILES), count(black_pawns, CENTER_FILES)
    return {
        "queenside": {"white": qs_w, "black": qs_b, "majority": majority(qs_w, qs_b)},
        "center": {"white": c_w, "black": c_b, "majority": majority(c_w, c_b)},
        "kingside": {"white": ks_w, "black": ks_b, "majority": majority(ks_w, ks_b)},
    }


def open_and_semi_open_files(
    white_pawns: list[str], black_pawns: list[str]
) -> dict[str, list[str]]:
    white_files = {file_char(p) for p in white_pawns}
    black_files = {file_char(p) for p in black_pawns}
    open_files: list[str] = []
    white_semi: list[str] = []
    black_semi: list[str] = []
    for f in FILES:
        w, b = f in white_files, f in black_files
        if not w and not b:
            open_files.append(f)
        elif not w and b:
            white_semi.append(f)
        elif w and not b:
            black_semi.append(f)
    return {
        "open": open_files,
        "white_semi_open": white_semi,
        "black_semi_open": black_semi,
    }


def _friendly_pawn_behind_on_same_file(
    pawns: list[str], sq: str, color: bool
) -> bool:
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
    """Friendly pawn on an adjacent file directly behind target_sq (supports it)."""
    tf, tr = file_char(target_sq), rank_num(target_sq)
    rear_rank = tr - 1 if color == chess.WHITE else tr + 1
    if rear_rank < 1 or rear_rank > 8:
        return False
    for p in pawns:
        pf, pr = file_char(p), rank_num(p)
        if pr != rear_rank:
            continue
        if abs(ord(pf) - ord(tf)) == 1:
            return True
    return False


def _pawn_attack_squares(sq: str, color: bool) -> list[str]:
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
    front = square_in_front(color, sq)
    if front is None:
        return False
    if front in enemy_pawns:
        return True
    for ep in enemy_pawns:
        if front in _pawn_attack_squares(ep, enemy_color):
            return True
    return False


def backward_pawns(board: chess.Board, pawns: list[str], color: bool) -> list[str]:
    """
    Backward pawn (adapted from chess_structure): not isolated; no friendly
    pawn on the same file behind; not defended by a pawn; cannot safely push.
    """
    enemy_color = not color
    enemy = pawn_squares(board, enemy_color)
    isolated = set(isolated_pawns(pawns))
    backward: list[str] = []
    for sq in pawns:
        if sq in isolated:
            continue
        if _friendly_pawn_behind_on_same_file(pawns, sq, color):
            continue
        if square_in_front(color, sq) is None:
            continue
        if _defended_by_friendly_pawn(pawns, sq, color):
            continue
        if not _enemy_pawn_blocks_safe_push(
            enemy, sq, color, enemy_color=enemy_color
        ):
            continue
        backward.append(sq)
    return sorted(backward, key=lambda s: (rank_num(s), file_char(s)))


def hanging_pawn_pairs(pawns: list[str], color: bool) -> list[str]:
    """
    Classic hanging pawns: advanced adjacent c+d (or d+e) pair with no friendly
    pawns on the neighboring outside files.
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


def extract_pawn_structure(board: chess.Board) -> dict[str, Any]:
    white = pawn_squares(board, chess.WHITE)
    black = pawn_squares(board, chess.BLACK)
    white_passed = passed_pawns(board, white, chess.WHITE)
    black_passed = passed_pawns(board, black, chess.BLACK)
    files = open_and_semi_open_files(white, black)
    return {
        "white_pawns": white,
        "black_pawns": black,
        "isolated": {
            "white": isolated_pawns(white),
            "black": isolated_pawns(black),
        },
        "doubled": {
            "white": doubled_pawn_groups(white),
            "black": doubled_pawn_groups(black),
        },
        "doubled_squares": {
            "white": doubled_pawn_squares(white),
            "black": doubled_pawn_squares(black),
        },
        "passed": {"white": white_passed, "black": black_passed},
        "connected_passed": {
            "white": connected_passed_pawns(white_passed),
            "black": connected_passed_pawns(black_passed),
        },
        "backward": {
            "white": backward_pawns(board, white, chess.WHITE),
            "black": backward_pawns(board, black, chess.BLACK),
        },
        "chains": {
            "white": pawn_chains(white, chess.WHITE),
            "black": pawn_chains(black, chess.BLACK),
        },
        "hanging_pawn_pairs": {
            "white": hanging_pawn_pairs(white, chess.WHITE),
            "black": hanging_pawn_pairs(black, chess.BLACK),
        },
        "pawn_islands": {
            "white": pawn_islands(white),
            "black": pawn_islands(black),
        },
        "majorities": pawn_majorities(white, black),
        "center": center_state(white, black),
        "files": files,
    }
