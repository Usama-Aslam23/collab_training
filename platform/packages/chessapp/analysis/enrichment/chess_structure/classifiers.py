"""
Named pawn-structure classifiers (official taxonomy only).

See catalog.OFFICIAL_STRUCTURE_IDS and README.md for the allowed structure list.
"""

from __future__ import annotations

from typing import Any

import chess

from chessapp.analysis.enrichment.chess_structure.catalog import OFFICIAL_STRUCTURE_IDS
from chessapp.analysis.enrichment.chess_structure.features import extract_position_features
from chessapp.analysis.enrichment.chess_structure.pawn import file_char, isolani_d_pawn, pawn_squares, rank_num

StructureHit = dict[str, Any]


def _pawn_on(board: chess.Board, sq: str, color: bool) -> bool:
    sq_int = chess.parse_square(sq)
    piece = board.piece_at(sq_int)
    return bool(piece and piece.piece_type == chess.PAWN and piece.color == color)


def _empty(board: chess.Board, sq: str) -> bool:
    return board.piece_at(chess.parse_square(sq)) is None


def _no_pawn_on_file(board: chess.Board, file_: str, color: bool) -> bool:
    return not any(file_char(p) == file_ for p in pawn_squares(board, color))


def _pawn_files(board: chess.Board, color: bool) -> set[str]:
    return {file_char(p) for p in pawn_squares(board, color)}


def _append_hit(hits: list[StructureHit], hit: StructureHit | None) -> None:
    if hit and hit["id"] in OFFICIAL_STRUCTURE_IDS:
        hits.append(hit)


def _detect_iqp(pawns: list[str], color: bool) -> StructureHit | None:
    d_sq = isolani_d_pawn(pawns, color)
    if not d_sq:
        return None
    side = "white" if color == chess.WHITE else "black"
    return {
        "id": "isolani",
        "side": side,
        "pawn": d_sq,
        "confidence": 0.9,
    }


def _detect_hanging_pawns(
    board: chess.Board, features: dict[str, Any], color: bool
) -> StructureHit | None:
    """c+d pair only on advanced ranks, no b/e support (README / ideas)."""
    if color == chess.WHITE and _detect_panov(board, "white"):
        return None
    if color == chess.BLACK and _detect_panov(board, "black"):
        return None
    key = "hanging_pawn_pairs_white" if color == chess.WHITE else "hanging_pawn_pairs_black"
    pairs = features.get(key) or []
    min_rank = 4 if color == chess.WHITE else 5
    cd = []
    for label in pairs:
        if "e" in label:
            continue
        sqs = label.split("-")
        if not all("c" in s or "d" in s for s in sqs):
            continue
        if all(rank_num(s) >= min_rank for s in sqs):
            cd.append(label)
    if not cd:
        return None
    side = "white" if color == chess.WHITE else "black"
    return {
        "id": "hanging_pawns",
        "side": side,
        "pair": cd[0],
        "confidence": 0.88,
    }


def _detect_caro_kann(board: chess.Board) -> StructureHit | None:
    """Caro-Kann: Black …c6 + …e6 spine; White has no e-pawn (ideas/caro-kann.txt)."""
    if not (_pawn_on(board, "c6", chess.BLACK) and _pawn_on(board, "e6", chess.BLACK)):
        return None
    if not _no_pawn_on_file(board, "e", chess.WHITE):
        return None
    # Slav: White e2/e3 + no c-pawn — not Caro
    if _white_slav_e_pawn(board) and _no_pawn_on_file(board, "c", chess.WHITE):
        return None
    return {
        "id": "caro_kann_formation",
        "orientation": "black",
        "black": ["c6", "e6"],
        "white": "no_e_pawn",
        "confidence": 0.86,
    }


def _white_slav_e_pawn(board: chess.Board) -> str | None:
    """White e-pawn on e2 or e3 (Slav kingside skeleton)."""
    for sq in pawn_squares(board, chess.WHITE):
        if file_char(sq) == "e" and rank_num(sq) in (2, 3):
            return sq
    return None


def _detect_slav(board: chess.Board) -> StructureHit | None:
    """Slav: Black …c6 + …e6; White has e2/e3 and no c-pawn (ideas/slav_strcture.txt)."""
    e_sq = _white_slav_e_pawn(board)
    if not (
        e_sq
        and _pawn_on(board, "c6", chess.BLACK)
        and _pawn_on(board, "e6", chess.BLACK)
        and _no_pawn_on_file(board, "c", chess.WHITE)
    ):
        return None
    return {
        "id": "slav_formation",
        "orientation": "white",
        "white": [e_sq],
        "black": ["c6", "e6"],
        "confidence": 0.86,
    }


def _detect_carlsbad(board: chess.Board, orientation: str) -> StructureHit | None:
    """Exchange QGD minority-attack skeleton; Black c6/c7 + d5, no Black e-pawn."""
    if orientation == "white":
        if not (_pawn_on(board, "d4", chess.WHITE) and _pawn_on(board, "e3", chess.WHITE)):
            return None
        if any(file_char(p) == "c" for p in pawn_squares(board, chess.WHITE)):
            return None
        black = pawn_squares(board, chess.BLACK)
        black_files = _pawn_files(board, chess.BLACK)
        if "d" not in black_files or "e" in black_files:
            return None
        if not _pawn_on(board, "d5", chess.BLACK):
            return None
        c_pawns = [p for p in black if file_char(p) == "c"]
        if not c_pawns:
            return None
        if not all(rank_num(p) in (6, 7) for p in c_pawns):
            return None
        return {
            "id": "carlsbad",
            "orientation": "white",
            "white": ["d4", "e3"],
            "black": sorted(c_pawns + ["d5"]),
            "plan_hints": ["minority_attack", "e4_break"],
            "confidence": 0.88,
        }
    # Black holds minority-attack side (colors reversed)
    if not (_pawn_on(board, "d5", chess.BLACK) and _pawn_on(board, "e6", chess.BLACK)):
        return None
    if any(file_char(p) == "c" for p in pawn_squares(board, chess.BLACK)):
        return None
    white = pawn_squares(board, chess.WHITE)
    white_files = _pawn_files(board, chess.WHITE)
    if "d" not in white_files or "e" in white_files:
        return None
    if not _pawn_on(board, "d4", chess.WHITE):
        return None
    c_pawns = [p for p in white if file_char(p) == "c"]
    if not c_pawns or not all(rank_num(p) in (2, 3) for p in c_pawns):
        return None
    return {
        "id": "carlsbad",
        "orientation": "black",
        "black": ["d5", "e6"],
        "white": sorted(c_pawns + ["d4"]),
        "plan_hints": ["minority_attack", "e5_break"],
        "confidence": 0.86,
    }


def _detect_stonewall_triangle(board: chess.Board, color: bool) -> StructureHit | None:
    """Canonical triangle: Black d5-e6-f5 / White d4-e3-f4 (simplifychess)."""
    if color == chess.WHITE:
        target = ("d4", "e3", "f4")
        hole = "e5"
    else:
        target = ("d5", "e6", "f5")
        hole = "e4"
    if not all(_pawn_on(board, sq, color) for sq in target):
        return None
    side = "white" if color == chess.WHITE else "black"
    return {
        "id": "stonewall",
        "side": side,
        "variant": "triangle",
        "pawns": list(target),
        "hole_square": hole,
        "confidence": 0.9,
    }


def _detect_stonewall_wall(board: chess.Board, color: bool) -> StructureHit | None:
    """Stonewall Attack wall: f4-e3-d4-c3 (White) / mirror for Black."""
    if color == chess.WHITE:
        target = ("f4", "e3", "d4", "c3")
        hole = "e5"
    else:
        target = ("f5", "e6", "d5", "c6")
        hole = "e4"
    if not all(_pawn_on(board, sq, color) for sq in target):
        return None
    side = "white" if color == chess.WHITE else "black"
    return {
        "id": "stonewall",
        "side": side,
        "variant": "wall",
        "pawns": list(target),
        "hole_square": hole,
        "confidence": 0.87,
    }


def _detect_stonewall(board: chess.Board, color: bool) -> StructureHit | None:
    return _detect_stonewall_triangle(board, color) or _detect_stonewall_wall(board, color)


def _black_d_anchor(board: chess.Board) -> str | None:
    """Single Black d-pawn on d6 or d7 (Maróczy / bind family)."""
    black_d = [p for p in pawn_squares(board, chess.BLACK) if file_char(p) == "d"]
    if len(black_d) != 1:
        return None
    sq = black_d[0]
    if rank_num(sq) not in (6, 7):
        return None
    # KID Boleslavsky wall (c6+d6, no …e5) is not a Maróczy bind
    if _pawn_on(board, "c6", chess.BLACK) and rank_num(sq) == 6 and not _pawn_on(board, "e5", chess.BLACK):
        return None
    return sq


def _detect_maroczy(board: chess.Board, orientation: str) -> StructureHit | None:
    """c+e clamp vs d-anchor; binder has no d-pawn."""
    if orientation == "white":
        if not (_pawn_on(board, "c4", chess.WHITE) and _pawn_on(board, "e4", chess.WHITE)):
            return None
        if not _no_pawn_on_file(board, "d", chess.WHITE):
            return None
        anchor = _black_d_anchor(board)
        if not anchor:
            return None
        if _pawn_on(board, "a6", chess.BLACK) and _pawn_on(board, "b6", chess.BLACK):
            return None
        return {
            "id": "maroczy",
            "orientation": "white",
            "binder": "white",
            "white_pawns": ["c4", "e4"],
            "black_anchor": anchor,
            "confidence": 0.82,
        }
    if not (_pawn_on(board, "c5", chess.BLACK) and _pawn_on(board, "e5", chess.BLACK)):
        return None
    if not _no_pawn_on_file(board, "d", chess.BLACK):
        return None
    white_d = [p for p in pawn_squares(board, chess.WHITE) if file_char(p) == "d"]
    if len(white_d) != 1 or rank_num(white_d[0]) not in (3, 4):
        return None
    if _pawn_on(board, "a3", chess.WHITE) and _pawn_on(board, "b3", chess.WHITE):
        return None
    return {
        "id": "maroczy",
        "orientation": "black",
        "binder": "black",
        "black_pawns": ["c5", "e5"],
        "white_anchor": white_d[0],
        "confidence": 0.8,
    }


def _detect_hedgehog(board: chess.Board, color: bool) -> StructureHit | None:
    """Spine a-b-d-e on 3rd/6th rank; exclude Scheveningen (no a-b spine)."""
    if color == chess.BLACK:
        spine = ("a6", "b6", "d6", "e6")
    else:
        spine = ("a3", "b3", "d3", "e3")
    if not all(_pawn_on(board, sq, color) for sq in spine):
        return None
    side = "white" if color == chess.WHITE else "black"
    return {
        "id": "hedgehog",
        "side": side,
        "spine": list(spine),
        "break_hints": ["b5", "d5"] if color == chess.BLACK else ["b4", "d4"],
        "confidence": 0.9,
    }


def _detect_scheveningen(board: chess.Board) -> StructureHit | None:
    """Open Sicilian: White e4 vs Black d6+e6; not Hedgehog spine."""
    if not (
        _pawn_on(board, "e4", chess.WHITE)
        and _pawn_on(board, "d6", chess.BLACK)
        and _pawn_on(board, "e6", chess.BLACK)
    ):
        return None
    if _pawn_on(board, "a6", chess.BLACK) and _pawn_on(board, "b6", chess.BLACK):
        return None
    return {
        "id": "scheveningen",
        "orientation": "white",
        "white": ["e4"],
        "black": ["d6", "e6"],
        "confidence": 0.82,
    }


def _detect_scheveningen_reversed(board: chess.Board) -> StructureHit | None:
    """Mirror: Black e5 vs White d3+e3."""
    if not (
        _pawn_on(board, "e5", chess.BLACK)
        and _pawn_on(board, "d3", chess.WHITE)
        and _pawn_on(board, "e3", chess.WHITE)
        and _no_pawn_on_file(board, "e", chess.WHITE)
    ):
        return None
    if _pawn_on(board, "a3", chess.WHITE) and _pawn_on(board, "b3", chess.WHITE):
        return None
    return {
        "id": "scheveningen",
        "orientation": "black",
        "black": ["e5"],
        "white": ["d3", "e3"],
        "confidence": 0.78,
    }


def _detect_najdorf_type_i(board: chess.Board) -> StructureHit | None:
    """Boleslavsky hole: e4 vs d6+e5, empty d5, no Black c-pawn; not KID Open (c4+e4)."""
    if not (
        _pawn_on(board, "e4", chess.WHITE)
        and _pawn_on(board, "d6", chess.BLACK)
        and _pawn_on(board, "e5", chess.BLACK)
        and _empty(board, "d5")
        and _no_pawn_on_file(board, "d", chess.WHITE)
        and _no_pawn_on_file(board, "c", chess.BLACK)
        and not _pawn_on(board, "c4", chess.WHITE)
    ):
        return None
    if _pawn_on(board, "a6", chess.BLACK) and _pawn_on(board, "b6", chess.BLACK):
        return None
    return {
        "id": "najdorf_type_i",
        "white": ["e4"],
        "black": ["d6", "e5"],
        "hole_square": "d5",
        "confidence": 0.85,
    }


def _detect_najdorf_type_ii(board: chess.Board) -> StructureHit | None:
    """Transposition: White d-pawn on d5 (exd5 recapture), Black d6+e5 — d5 hole filled."""
    if not (
        _pawn_on(board, "e4", chess.WHITE)
        and _pawn_on(board, "d5", chess.WHITE)
        and _pawn_on(board, "d6", chess.BLACK)
        and _pawn_on(board, "e5", chess.BLACK)
        and not _pawn_on(board, "c4", chess.WHITE)
    ):
        return None
    return {
        "id": "najdorf_type_i_i",
        "white": ["e4", "d5"],
        "black": ["d6", "e5"],
        "confidence": 0.8,
    }


def _detect_dragon(board: chess.Board, color: bool) -> StructureHit | None:
    if color == chess.BLACK:
        pawns = ("d6", "g6", "h7")
        bishop_sq = "g7"
    else:
        pawns = ("d3", "g3", "h2")
        bishop_sq = "g2"
    if not all(_pawn_on(board, sq, color) for sq in pawns):
        return None
    bishop = board.piece_at(chess.parse_square(bishop_sq))
    if not bishop or bishop.piece_type != chess.BISHOP or bishop.color != color:
        return None
    side = "white" if color == chess.WHITE else "black"
    return {
        "id": "dragon",
        "side": side,
        "pawns": list(pawns),
        "bishop": bishop_sq,
        "confidence": 0.86 if color == chess.BLACK else 0.72,
    }


def _detect_panov(board: chess.Board, orientation: str) -> StructureHit | None:
    """d4+c5 vs missing c/e exchange skeleton."""
    if orientation == "white":
        if not (
            _pawn_on(board, "d4", chess.WHITE)
            and _pawn_on(board, "c5", chess.WHITE)
            and _no_pawn_on_file(board, "e", chess.WHITE)
            and _no_pawn_on_file(board, "c", chess.BLACK)
        ):
            return None
        return {
            "id": "panov",
            "orientation": "white",
            "white": ["d4", "c5"],
            "confidence": 0.84,
        }
    if not (
        _pawn_on(board, "d5", chess.BLACK)
        and _pawn_on(board, "c4", chess.BLACK)
        and _no_pawn_on_file(board, "e", chess.BLACK)
        and _no_pawn_on_file(board, "c", chess.WHITE)
    ):
        return None
    return {
        "id": "panov",
        "orientation": "black",
        "black": ["d5", "c4"],
        "confidence": 0.82,
    }


def _detect_open_kid(board: chess.Board) -> StructureHit | None:
    """KID Open / Boleslavsky wall: White c4+e4 (no d) vs Black d6+e5 or …c6+d6."""
    if not (
        _pawn_on(board, "c4", chess.WHITE)
        and _pawn_on(board, "e4", chess.WHITE)
        and _pawn_on(board, "d6", chess.BLACK)
        and _no_pawn_on_file(board, "d", chess.WHITE)
    ):
        return None
    if _pawn_on(board, "d5", chess.WHITE):
        return None
    black_pawns: list[str]
    if _pawn_on(board, "e5", chess.BLACK):
        black_pawns = ["d6", "e5"]
        variant = "exchange"
    elif _pawn_on(board, "c6", chess.BLACK):
        black_pawns = ["c6", "d6"]
        variant = "boleslavsky_wall"
    else:
        return None
    return {
        "id": "open_kid",
        "variant": variant,
        "white": ["c4", "e4"],
        "black": black_pawns,
        "confidence": 0.84,
    }


def _detect_open_kid_reversed(board: chess.Board) -> StructureHit | None:
    """Mirror: Black c5+e5 vs White d3+e4."""
    if not (
        _pawn_on(board, "c5", chess.BLACK)
        and _pawn_on(board, "e5", chess.BLACK)
        and _pawn_on(board, "d3", chess.WHITE)
        and _pawn_on(board, "e4", chess.WHITE)
        and _no_pawn_on_file(board, "d", chess.BLACK)
    ):
        return None
    if _pawn_on(board, "d4", chess.BLACK):
        return None
    return {
        "id": "open_kid",
        "orientation": "black",
        "black": ["c5", "e5"],
        "white": ["d3", "e4"],
        "confidence": 0.82,
    }


def _detect_french_type_i(board: chess.Board, orientation: str) -> StructureHit | None:
    if orientation == "white":
        if not (
            _pawn_on(board, "d4", chess.WHITE)
            and _pawn_on(board, "c3", chess.WHITE)
            and _pawn_on(board, "e5", chess.WHITE)
            and _pawn_on(board, "e6", chess.BLACK)
            and _pawn_on(board, "d5", chess.BLACK)
        ):
            return None
        return {
            "id": "french_type_i",
            "orientation": "white",
            "white": ["d4", "c3", "e5"],
            "black": ["e6", "d5"],
            "confidence": 0.88,
        }
    if not (
        _pawn_on(board, "d5", chess.BLACK)
        and _pawn_on(board, "c6", chess.BLACK)
        and _pawn_on(board, "e4", chess.BLACK)
        and _pawn_on(board, "e3", chess.WHITE)
        and _pawn_on(board, "d4", chess.WHITE)
    ):
        return None
    return {
        "id": "french_type_i",
        "orientation": "black",
        "black": ["d5", "c6", "e4"],
        "white": ["e3", "d4"],
        "confidence": 0.86,
    }


def _detect_rauzer_formation(board: chess.Board) -> StructureHit | None:
    """Exchange KID / Rauzer: White c4+e4 vs Black c6+e5; open d-file."""
    if not (
        _pawn_on(board, "c4", chess.WHITE)
        and _pawn_on(board, "e4", chess.WHITE)
        and _pawn_on(board, "c6", chess.BLACK)
        and _pawn_on(board, "e5", chess.BLACK)
        and _no_pawn_on_file(board, "d", chess.WHITE)
        and _no_pawn_on_file(board, "d", chess.BLACK)
    ):
        return None
    return {
        "id": "rauzer_formation",
        "white": ["c4", "e4"],
        "black": ["c6", "e5"],
        "confidence": 0.85,
    }


def _detect_e5_chain(board: chess.Board, orientation: str) -> StructureHit | None:
    """White d4+e5 chain vs Black d5+e6 (French Advance / e5-chain family)."""
    if orientation == "white":
        if not (
            _pawn_on(board, "d4", chess.WHITE)
            and _pawn_on(board, "e5", chess.WHITE)
            and _pawn_on(board, "d5", chess.BLACK)
            and _pawn_on(board, "e6", chess.BLACK)
        ):
            return None
        return {
            "id": "e5_chain",
            "orientation": "white",
            "white": ["d4", "e5"],
            "black": ["d5", "e6"],
            "confidence": 0.83,
        }
    if not (
        _pawn_on(board, "d5", chess.BLACK)
        and _pawn_on(board, "e4", chess.BLACK)
        and _pawn_on(board, "d4", chess.WHITE)
        and _pawn_on(board, "e3", chess.WHITE)
    ):
        return None
    return {
        "id": "e5_chain",
        "orientation": "black",
        "black": ["d5", "e4"],
        "white": ["d4", "e3"],
        "confidence": 0.81,
    }


def _detect_kid_complex(board: chess.Board, orientation: str) -> StructureHit | None:
    if orientation == "white":
        if not (
            _pawn_on(board, "c4", chess.WHITE)
            and _pawn_on(board, "d5", chess.WHITE)
            and _pawn_on(board, "e4", chess.WHITE)
            and _pawn_on(board, "d6", chess.BLACK)
            and _pawn_on(board, "e5", chess.BLACK)
        ):
            return None
        return {
            "id": "kid_complex",
            "orientation": "white",
            "white": ["c4", "d5", "e4"],
            "black": ["d6", "e5"],
            "confidence": 0.86,
        }
    if not (
        _pawn_on(board, "c5", chess.BLACK)
        and _pawn_on(board, "d4", chess.BLACK)
        and _pawn_on(board, "e5", chess.BLACK)
        and _pawn_on(board, "d3", chess.WHITE)
        and _pawn_on(board, "e4", chess.WHITE)
    ):
        return None
    return {
        "id": "kid_complex",
        "orientation": "black",
        "black": ["c5", "d4", "e5"],
        "white": ["d3", "e4"],
        "confidence": 0.84,
    }


def classify_structures(
    board_or_fen: chess.Board | str,
    features: dict[str, Any] | None = None,
) -> list[StructureHit]:
    """
    Return all structure labels that match the position, sorted by confidence descending.
    """
    board = board_or_fen if isinstance(board_or_fen, chess.Board) else chess.Board(board_or_fen)
    feat = features if features is not None else extract_position_features(board)

    hits: list[StructureHit] = []

    for color in (chess.WHITE, chess.BLACK):
        _append_hit(hits, _detect_iqp(feat["white_pawns" if color == chess.WHITE else "black_pawns"], color))
        _append_hit(hits, _detect_hanging_pawns(board, feat, color))
        _append_hit(hits, _detect_stonewall(board, color))
        _append_hit(hits, _detect_hedgehog(board, color))
        _append_hit(hits, _detect_dragon(board, color))

    for detector in (
        lambda: _detect_caro_kann(board),
        lambda: _detect_slav(board),
        lambda: _detect_carlsbad(board, "white"),
        lambda: _detect_carlsbad(board, "black"),
        lambda: _detect_maroczy(board, "white"),
        lambda: _detect_maroczy(board, "black"),
        lambda: _detect_scheveningen(board),
        lambda: _detect_scheveningen_reversed(board),
        lambda: _detect_najdorf_type_i(board),
        lambda: _detect_najdorf_type_ii(board),
        lambda: _detect_panov(board, "white"),
        lambda: _detect_panov(board, "black"),
        lambda: _detect_rauzer_formation(board),
        lambda: _detect_open_kid(board),
        lambda: _detect_open_kid_reversed(board),
        lambda: _detect_e5_chain(board, "white"),
        lambda: _detect_e5_chain(board, "black"),
        lambda: _detect_french_type_i(board, "white"),
        lambda: _detect_french_type_i(board, "black"),
        lambda: _detect_kid_complex(board, "white"),
        lambda: _detect_kid_complex(board, "black"),
    ):
        _append_hit(hits, detector())

    hits.sort(key=lambda h: float(h.get("confidence", 0)), reverse=True)
    return hits


def analyze_position(board_or_fen: chess.Board | str) -> dict[str, Any]:
    """Full structural analysis: features + structure classifiers."""
    board = board_or_fen if isinstance(board_or_fen, chess.Board) else chess.Board(board_or_fen)
    features = extract_position_features(board)
    structures = classify_structures(board, features)
    return {
        "features": features,
        "structures": structures,
        "primary_structure": structures[0]["id"] if structures else None,
    }
