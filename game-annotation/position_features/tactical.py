"""Tactical basics (doc.md §22) — candidates local; verified via ChessGrammar."""

from __future__ import annotations

from typing import Any

import chess

from position_features.chessgrammar_client import (
    CHESSGRAMMAR_PATTERNS,
    ChessGrammarError,
    extract_tactics_from_fen,
)
from position_features.forcing import extract_forcing_moves
from position_features.geometry import COLOR_NAME, PIECE_NAME, square_name
from position_features.piece_safety import extract_piece_safety


def _candidate(motif: str, side: str, evidence: dict[str, Any]) -> dict[str, Any]:
    return {"motif": motif, "side": side, "evidence": evidence, "source": "geometric"}


def _absolute_pins(board: chess.Board) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for color in (chess.WHITE, chess.BLACK):
        for sq in chess.SQUARES:
            piece = board.piece_at(sq)
            if piece is None or piece.color != color or piece.piece_type == chess.KING:
                continue
            if board.is_pinned(color, sq):
                out.append(
                    _candidate(
                        "absolute_pin",
                        COLOR_NAME[color],
                        {
                            "square": square_name(sq),
                            "piece": PIECE_NAME[piece.piece_type],
                        },
                    )
                )
    return out


def _hanging_candidates(board: chess.Board) -> list[dict[str, Any]]:
    safety = extract_piece_safety(board)
    out: list[dict[str, Any]] = []
    for detail in safety["details"]:
        if detail["hanging"]:
            out.append(
                _candidate(
                    "hanging_piece",
                    detail["color"],
                    {
                        "square": detail["square"],
                        "piece": detail["piece"],
                        "attacker_count": detail["attacker_count"],
                    },
                )
            )
    return out


def _check_candidates(board: chess.Board) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    if board.is_check():
        checkers = list(board.checkers())
        motif = "double_check" if len(checkers) >= 2 else "check"
        out.append(
            _candidate(
                motif,
                COLOR_NAME[not board.turn],  # side delivering check
                {
                    "side_to_move": COLOR_NAME[board.turn],
                    "checker_squares": [square_name(s) for s in checkers],
                },
            )
        )
    return out


def _discovered_check_candidates(board: chess.Board) -> list[dict[str, Any]]:
    """
    Geometric candidate: a move by a piece that is not checking, after which
    a friendly slider gives check (unmask). Conservative: sample legal moves
    of the side to move only.
    """
    out: list[dict[str, Any]] = []
    color = board.turn
    for move in board.legal_moves:
        if board.gives_check(move):
            # Direct check — skip for discovered-only candidates
            board.push(move)
            # If still check after removing the moved piece from consideration
            # is hard; instead: was the check already present before? Simple:
            # if the moved piece does not attack the king but position is check.
            board.pop()
            continue
        board.push(move)
        if board.is_check():
            # Moving piece itself may or may not attack — if checkers don't
            # include the to-square, it's a discovery.
            checkers = set(board.checkers())
            if move.to_square not in checkers and checkers:
                out.append(
                    _candidate(
                        "discovered_check",
                        COLOR_NAME[color],
                        {
                            "move": move.uci(),
                            "checker_squares": [square_name(s) for s in checkers],
                        },
                    )
                )
                board.pop()
                break  # one example is enough as candidate signal
        board.pop()
    return out


def _fork_candidates(board: chess.Board) -> list[dict[str, Any]]:
    """Knight (or piece+king) attacking 2+ enemy pieces — geometric candidate."""
    out: list[dict[str, Any]] = []
    for sq in chess.SQUARES:
        piece = board.piece_at(sq)
        if piece is None:
            continue
        victims: list[dict[str, str]] = []
        for target in board.attacks(sq):
            tp = board.piece_at(target)
            if tp is None or tp.color == piece.color:
                continue
            if tp.piece_type in (
                chess.KING,
                chess.QUEEN,
                chess.ROOK,
                chess.BISHOP,
                chess.KNIGHT,
            ):
                victims.append(
                    {
                        "square": square_name(target),
                        "piece": PIECE_NAME[tp.piece_type],
                    }
                )
        if len(victims) < 2:
            continue
        if piece.piece_type == chess.KNIGHT or any(v["piece"] == "king" for v in victims):
            out.append(
                _candidate(
                    "fork",
                    COLOR_NAME[piece.color],
                    {
                        "square": square_name(sq),
                        "piece": PIECE_NAME[piece.piece_type],
                        "targets": victims,
                    },
                )
            )
    return out


def _skewer_candidates(board: chess.Board) -> list[dict[str, Any]]:
    """
    Line piece attacks a valuable piece with a same-or-lower value piece beyond
    on the same clear ray (geometric candidate).
    """
    value = {
        chess.KING: 10000,
        chess.QUEEN: 900,
        chess.ROOK: 500,
        chess.BISHOP: 330,
        chess.KNIGHT: 320,
        chess.PAWN: 100,
    }
    out: list[dict[str, Any]] = []
    for sq in chess.SQUARES:
        piece = board.piece_at(sq)
        if piece is None or piece.piece_type not in (chess.QUEEN, chess.ROOK, chess.BISHOP):
            continue
        for target in board.attacks(sq):
            front = board.piece_at(target)
            if front is None or front.color == piece.color:
                continue
            if front.piece_type not in (chess.KING, chess.QUEEN, chess.ROOK):
                continue
            # Look beyond front along the ray
            ff, fr = chess.square_file(target), chess.square_rank(target)
            sf, sr = chess.square_file(sq), chess.square_rank(sq)
            df = 0 if ff == sf else (1 if ff > sf else -1)
            dr = 0 if fr == sr else (1 if fr > sr else -1)
            if df == 0 and dr == 0:
                continue
            f, r = ff + df, fr + dr
            while 0 <= f <= 7 and 0 <= r <= 7:
                beyond = chess.square(f, r)
                bp = board.piece_at(beyond)
                if bp is not None:
                    if bp.color != piece.color and value[bp.piece_type] <= value[front.piece_type]:
                        out.append(
                            _candidate(
                                "skewer",
                                COLOR_NAME[piece.color],
                                {
                                    "attacker": square_name(sq),
                                    "front": square_name(target),
                                    "front_piece": PIECE_NAME[front.piece_type],
                                    "back": square_name(beyond),
                                    "back_piece": PIECE_NAME[bp.piece_type],
                                },
                            )
                        )
                    break
                f += df
                r += dr
    return out


def _promotion_and_mate_threats(board: chess.Board) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    forcing = extract_forcing_moves(board)
    for color_name, block in forcing.items():
        if block["promotions"]:
            out.append(
                _candidate(
                    "promotion_threat",
                    color_name,
                    {"moves": block["promotions"][:5]},
                )
            )
        if block["checkmates"]:
            out.append(
                _candidate(
                    "mate_threat",
                    color_name,
                    {"moves": block["checkmates"][:5]},
                )
            )
    return out


def extract_candidate_motifs(board: chess.Board) -> list[dict[str, Any]]:
    candidates: list[dict[str, Any]] = []
    candidates.extend(_check_candidates(board))
    candidates.extend(_absolute_pins(board))
    candidates.extend(_hanging_candidates(board))
    candidates.extend(_discovered_check_candidates(board))
    candidates.extend(_fork_candidates(board))
    candidates.extend(_skewer_candidates(board))
    candidates.extend(_promotion_and_mate_threats(board))
    # Deduplicate by motif+side+evidence square-ish
    return candidates


def _normalize_verified(tactics: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for t in tactics:
        motif = t.get("pattern") or t.get("type") or t.get("motif")
        if not motif:
            continue
        out.append(
            {
                "motif": str(motif),
                "side": t.get("side") or t.get("color"),
                "evidence": {
                    k: v
                    for k, v in t.items()
                    if k not in ("pattern", "type", "motif")
                },
                "source": "chessgrammar",
            }
        )
    return out


def extract_tactical_basics(
    board: chess.Board,
    *,
    verify: bool = False,
    chessgrammar_base_url: str | None = None,
    chessgrammar_api_key: str | None = None,
    chessgrammar_timeout_s: float = 25.0,
) -> dict[str, Any]:
    """
    Return candidate_motifs always; verified_motifs only when verify=True.

    On ChessGrammar failure, verified stays empty and error is recorded —
    candidates are never dropped.
    """
    candidates = extract_candidate_motifs(board)
    verified: list[dict[str, Any]] = []
    verification: dict[str, Any] = {
        "requested": verify,
        "attempted": False,
        "ok": False,
        "error": None,
    }

    if verify:
        verification["attempted"] = True
        try:
            raw = extract_tactics_from_fen(
                fen=board.fen(),
                base_url=chessgrammar_base_url,
                api_key=chessgrammar_api_key,
                patterns=list(CHESSGRAMMAR_PATTERNS),
                timeout_s=chessgrammar_timeout_s,
            )
            verified = _normalize_verified(raw)
            verification["ok"] = True
        except ChessGrammarError as exc:
            verification["error"] = str(exc)
        except Exception as exc:  # noqa: BLE001 — keep extractor resilient
            verification["error"] = f"unexpected: {exc}"

    return {
        "candidate_motifs": candidates,
        "verified_motifs": verified,
        "verification": verification,
    }
