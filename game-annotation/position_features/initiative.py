"""Threat candidates and initiative signals (doc.md §19.1 / §20)."""

from __future__ import annotations

from typing import Any

import chess

from position_features.geometry import (
    COLOR_NAME,
    attacker_refs,
    square_name,
)
from position_features.forcing import extract_forcing_moves
from position_features.king_safety import extract_king_side
from position_features.phase import extract_game_phase
from position_features.piece_safety import analyze_piece


def _queen_squares(board: chess.Board, color: bool) -> list[int]:
    return list(board.pieces(chess.QUEEN, color))


def _attacks_on_queens(board: chess.Board, attacker_color: bool) -> list[dict[str, Any]]:
    """Enemy queens attacked by attacker_color."""
    enemy = not attacker_color
    out: list[dict[str, Any]] = []
    for qsq in _queen_squares(board, enemy):
        attackers = attacker_refs(board, qsq, attacker_color)
        if attackers:
            out.append(
                {
                    "target_square": square_name(qsq),
                    "target_piece": "queen",
                    "attackers": attackers,
                    "attacker_count": len(attackers),
                }
            )
    out.sort(key=lambda d: d["target_square"])
    return out


def _loose_piece_attacks(board: chess.Board, attacker_color: bool) -> list[dict[str, Any]]:
    """
    Attacks on undefended enemy non-king pieces (loose = undefended, doc §9.2).
    Prefer rook/minor/queen targets; include pawns only when hanging.
    """
    enemy = not attacker_color
    out: list[dict[str, Any]] = []
    for sq in chess.SQUARES:
        piece = board.piece_at(sq)
        if piece is None or piece.color != enemy or piece.piece_type == chess.KING:
            continue
        info = analyze_piece(board, sq)
        if info is None:
            continue
        if not info["undefended"]:
            continue
        if not info["attacked"]:
            continue
        # Only count if attacker_color is among attackers
        if not any(a["color"] == COLOR_NAME[attacker_color] for a in info["attackers"]):
            continue
        out.append(
            {
                "target_square": info["square"],
                "target_piece": info["piece"],
                "attackers": [
                    a
                    for a in info["attackers"]
                    if a["color"] == COLOR_NAME[attacker_color]
                ],
                "hanging": info["hanging"],
            }
        )
    out.sort(key=lambda d: (d["target_square"][1], d["target_square"][0]))
    return out


def _promotion_threats(board: chess.Board, color: bool) -> list[str]:
    """Legal promotions available for color (turn-safe copy)."""
    forcing = extract_forcing_moves(board)
    return list(forcing[COLOR_NAME[color]]["promotions"])


def _king_zone_attacker_count(board: chess.Board, defending_color: bool) -> int:
    phase = extract_game_phase(board)["phase"]
    ks = extract_king_side(board, defending_color, phase)
    return len(ks.get("enemy_attackers") or [])


def extract_threats_for_side(board: chess.Board, color: bool) -> dict[str, Any]:
    forcing = extract_forcing_moves(board)[COLOR_NAME[color]]
    queen_attacks = _attacks_on_queens(board, color)
    loose = _loose_piece_attacks(board, color)
    # Prefer undefended rook/minor/queen in the loose list summary
    loose_major = [
        x
        for x in loose
        if x["target_piece"] in ("queen", "rook", "bishop", "knight")
    ]
    promotions = _promotion_threats(board, color)
    enemy = not color
    return {
        "queen_attacks": queen_attacks,
        "queen_attack_count": len(queen_attacks),
        "loose_piece_attacks": loose,
        "loose_piece_attack_count": len(loose),
        "loose_major_piece_attacks": loose_major,
        "loose_major_piece_attack_count": len(loose_major),
        "promotion_threats": promotions,
        "promotion_threat_count": len(promotions),
        "checks": forcing["check_count"],
        "captures": forcing["capture_count"],
        "checkmates": forcing["checkmate_count"],
        "forcing_move_count": (
            forcing["check_count"]
            + forcing["capture_count"]
            + forcing["promotion_count"]
        ),
        "king_zone_attackers": _king_zone_attacker_count(board, enemy),
    }


def extract_initiative(board: chess.Board) -> dict[str, Any]:
    """Raw initiative signals for both sides — no aggregate score."""
    return {
        COLOR_NAME[chess.WHITE]: extract_threats_for_side(board, chess.WHITE),
        COLOR_NAME[chess.BLACK]: extract_threats_for_side(board, chess.BLACK),
    }
