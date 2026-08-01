"""Coordination, batteries, and shared target pressure (doc.md §21)."""

from __future__ import annotations

from typing import Any

import chess

from position_features.geometry import (
    COLOR_NAME,
    PIECE_NAME,
    attacker_refs,
    king_zone,
    square_name,
)
from position_features.piece_safety import extract_piece_safety
from position_features.rook_activity import (
    _pieces_between,
    connected_rooks,
    doubled_rooks_on_file,
)


def _aligned(a: int, b: int) -> str | None:
    """Return 'file', 'rank', 'diagonal', or None."""
    af, ar = chess.square_file(a), chess.square_rank(a)
    bf, br = chess.square_file(b), chess.square_rank(b)
    if af == bf:
        return "file"
    if ar == br:
        return "rank"
    if abs(af - bf) == abs(ar - br):
        return "diagonal"
    return None


def _pieces_between_diagonal(board: chess.Board, a: int, b: int) -> bool:
    af, ar = chess.square_file(a), chess.square_rank(a)
    bf, br = chess.square_file(b), chess.square_rank(b)
    if abs(af - bf) != abs(ar - br) or a == b:
        return True
    df = 1 if bf > af else -1
    dr = 1 if br > ar else -1
    f, r = af + df, ar + dr
    while f != bf or r != br:
        if board.piece_at(chess.square(f, r)):
            return True
        f += df
        r += dr
    return False


def _clear_between(board: chess.Board, a: int, b: int) -> bool:
    kind = _aligned(a, b)
    if kind is None:
        return False
    if kind in ("file", "rank"):
        return not _pieces_between(board, a, b)
    return not _pieces_between_diagonal(board, a, b)


def _ray_beyond(board: chess.Board, front: int, back: int) -> list[str]:
    """Squares beyond `front` continuing away from `back` until blocked/edge."""
    ff, fr = chess.square_file(front), chess.square_rank(front)
    bf, br = chess.square_file(back), chess.square_rank(back)
    df = 0 if ff == bf else (1 if ff > bf else -1)
    dr = 0 if fr == br else (1 if fr > br else -1)
    if df == 0 and dr == 0:
        return []
    out: list[str] = []
    f, r = ff + df, fr + dr
    while 0 <= f <= 7 and 0 <= r <= 7:
        sq = chess.square(f, r)
        out.append(square_name(sq))
        if board.piece_at(sq):
            break
        f += df
        r += dr
    return out


def _battery_type(front_type: int, back_type: int) -> str | None:
    if back_type == chess.QUEEN and front_type == chess.BISHOP:
        return "queen_bishop"
    if back_type == chess.QUEEN and front_type == chess.ROOK:
        return "queen_rook"
    if back_type == chess.ROOK and front_type == chess.ROOK:
        return "rook_rook"
    if back_type == chess.BISHOP and front_type == chess.BISHOP:
        return "bishop_bishop"
    if back_type == chess.QUEEN and front_type == chess.QUEEN:
        return "queen_queen"
    return None


def detect_batteries(board: chess.Board, color: bool) -> list[dict[str, Any]]:
    """
    Line-piece batteries: two friendly sliders on the same clear line,
    with the rear piece supporting the front one along that line.
    """
    sliders = [
        sq
        for sq in chess.SQUARES
        if (p := board.piece_at(sq))
        and p.color == color
        and p.piece_type in (chess.QUEEN, chess.ROOK, chess.BISHOP)
    ]
    batteries: list[dict[str, Any]] = []
    seen: set[tuple[str, str]] = set()

    for i, a in enumerate(sliders):
        for b in sliders[i + 1 :]:
            kind = _aligned(a, b)
            if kind is None:
                continue
            pa, pb = board.piece_at(a), board.piece_at(b)
            if pa is None or pb is None:
                continue
            # Diagonal batteries need diagonal pieces; rank/file need orthogonal.
            if kind == "diagonal":
                if pa.piece_type == chess.ROOK or pb.piece_type == chess.ROOK:
                    continue
            else:
                if pa.piece_type == chess.BISHOP or pb.piece_type == chess.BISHOP:
                    continue
            if not _clear_between(board, a, b):
                continue

            # Front piece = farther in the attack direction toward enemy side,
            # or simply the one closer to the opponent's back rank.
            if color == chess.WHITE:
                front, back = (a, b) if chess.square_rank(a) >= chess.square_rank(b) else (b, a)
            else:
                front, back = (a, b) if chess.square_rank(a) <= chess.square_rank(b) else (b, a)

            # If same rank (horizontal battery), keep file order arbitrary but stable.
            if chess.square_rank(a) == chess.square_rank(b):
                front, back = (a, b) if chess.square_file(a) >= chess.square_file(b) else (b, a)

            front_piece = board.piece_at(front)
            back_piece = board.piece_at(back)
            if front_piece is None or back_piece is None:
                continue
            btype = _battery_type(front_piece.piece_type, back_piece.piece_type)
            if btype is None:
                # Try swapped orientation (queen in front of rook is still a battery).
                btype = _battery_type(back_piece.piece_type, front_piece.piece_type)
                if btype is None:
                    continue
                front, back = back, front
                front_piece, back_piece = back_piece, front_piece

            key = tuple(sorted([square_name(front), square_name(back)]))
            if key in seen:
                continue
            seen.add(key)

            beyond = _ray_beyond(board, front, back)
            target = None
            if beyond:
                tip = chess.parse_square(beyond[-1])
                tip_piece = board.piece_at(tip)
                if tip_piece and tip_piece.color != color:
                    target = {
                        "square": beyond[-1],
                        "piece": PIECE_NAME[tip_piece.piece_type],
                    }

            batteries.append(
                {
                    "type": btype,
                    "alignment": kind,
                    "front": square_name(front),
                    "back": square_name(back),
                    "front_piece": PIECE_NAME[front_piece.piece_type],
                    "back_piece": PIECE_NAME[back_piece.piece_type],
                    "ray_beyond_front": beyond,
                    "target": target,
                }
            )

    batteries.sort(key=lambda d: (d["type"], d["front"], d["back"]))
    return batteries


def shared_target_pressure(board: chess.Board, viewing_color: bool) -> list[dict[str, Any]]:
    """
    For every enemy piece/pawn: attackers, defenders, counts, net pressure.
    Viewing color is the attacking side.
    """
    enemy = not viewing_color
    out: list[dict[str, Any]] = []
    for sq in chess.SQUARES:
        piece = board.piece_at(sq)
        if piece is None or piece.color != enemy:
            continue
        attackers = attacker_refs(board, sq, viewing_color)
        defenders = attacker_refs(board, sq, enemy)
        if not attackers and not defenders:
            continue
        out.append(
            {
                "square": square_name(sq),
                "piece": PIECE_NAME[piece.piece_type],
                "color": COLOR_NAME[enemy],
                "attackers": attackers,
                "defenders": defenders,
                "attacker_count": len(attackers),
                "defender_count": len(defenders),
                "net_pressure": len(attackers) - len(defenders),
            }
        )
    out.sort(key=lambda d: (-d["net_pressure"], d["square"][1], d["square"][0]))
    return out


def _joint_king_zone_attackers(board: chess.Board, defending_color: bool) -> list[dict[str, str]]:
    king_sq = board.king(defending_color)
    if king_sq is None:
        return []
    zone = king_zone(square_name(king_sq))
    attacker_squares: set[int] = set()
    for z in zone:
        attacker_squares |= set(board.attackers(not defending_color, chess.parse_square(z)))
    refs = []
    for sq in sorted(attacker_squares):
        piece = board.piece_at(sq)
        if piece is None:
            continue
        refs.append({"square": square_name(sq), "piece": PIECE_NAME[piece.piece_type]})
    refs.sort(key=lambda r: (r["square"][1], r["square"][0]))
    return refs


def _multi_attacked_targets(pressure: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        {
            "square": p["square"],
            "piece": p["piece"],
            "attacker_count": p["attacker_count"],
            "defender_count": p["defender_count"],
            "net_pressure": p["net_pressure"],
        }
        for p in pressure
        if p["attacker_count"] >= 2
    ]


def _multi_defended_friendly(board: chess.Board, color: bool) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for sq in chess.SQUARES:
        piece = board.piece_at(sq)
        if piece is None or piece.color != color or piece.piece_type == chess.KING:
            continue
        defenders = attacker_refs(board, sq, color)
        if len(defenders) >= 2:
            out.append(
                {
                    "square": square_name(sq),
                    "piece": PIECE_NAME[piece.piece_type],
                    "defender_count": len(defenders),
                }
            )
    out.sort(key=lambda d: (-d["defender_count"], d["square"][1], d["square"][0]))
    return out


def extract_coordination(board: chess.Board) -> dict[str, Any]:
    safety = extract_piece_safety(board)

    def side_block(color: bool) -> dict[str, Any]:
        name = COLOR_NAME[color]
        pressure = shared_target_pressure(board, color)
        batteries = detect_batteries(board, color)
        undefended = safety[f"{name}_undefended"]
        # Defended = non-king pieces that are not undefended
        defended: list[str] = []
        for detail in safety["details"]:
            if detail["color"] != name:
                continue
            if not detail["undefended"]:
                defended.append(detail["square"])
        defended.sort(key=lambda s: (s[1], s[0]))

        return {
            "defended_pieces": defended,
            "undefended_pieces": list(undefended),
            "connected_rooks": connected_rooks(board, color),
            "doubled_rooks": doubled_rooks_on_file(board, color),
            "batteries": batteries,
            "shared_target_pressure": pressure,
            "multi_attacker_targets": _multi_attacked_targets(pressure),
            "multi_defended_pieces": _multi_defended_friendly(board, color),
            "king_zone_joint_attackers": _joint_king_zone_attackers(board, not color),
        }

    return {
        "white": side_block(chess.WHITE),
        "black": side_block(chess.BLACK),
    }
