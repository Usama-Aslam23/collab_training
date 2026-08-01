"""Top-level position feature extractor (doc.md First Production Scope)."""

from __future__ import annotations

from typing import Any

import chess

from position_features.activity import extract_activity
from position_features.board_state import extract_board_state
from position_features.center import extract_center
from position_features.coordination import extract_coordination
from position_features.forcing import extract_forcing_moves
from position_features.geometry import parse_board
from position_features.initiative import extract_initiative
from position_features.king_safety import extract_king_safety
from position_features.material import extract_material
from position_features.mobility import extract_mobility
from position_features.pawn_structure import extract_pawn_structure
from position_features.phase import extract_game_phase
from position_features.piece_safety import extract_piece_safety
from position_features.rook_activity import extract_rook_activity
from position_features.development import extract_development
from position_features.structure_extras import extract_structure_extras
from position_features.structure_tags import extract_structure_tags
from position_features.tactical import extract_tactical_basics
from position_features.version import FEATURE_EXTRACTOR_VERSION


def extract_features(
    fen: str | chess.Board,
    *,
    move_history: list[str] | None = None,
    ply: int | None = None,
    verify_tactics: bool = False,
    chessgrammar_base_url: str | None = None,
    chessgrammar_api_key: str | None = None,
) -> dict[str, Any]:
    """
    Extract deterministic position features from a FEN (or Board).

    Only `fen` is required. History-dependent fields stay null/empty when
    `move_history` is not supplied (doc §3.5 / §24).

    Set `verify_tactics=True` to call ChessGrammar for verified_motifs
    (optional API key via arg or CHESSGRAMMAR_API_KEY env).
    """
    board = parse_board(fen)
    if not board.is_valid():
        status = board.status()
        raise ValueError(f"Invalid position: status={status}")

    board_state = extract_board_state(board)
    pawn = extract_pawn_structure(board)
    phase_info = extract_game_phase(board)

    if move_history:
        board_state["is_repetition"] = _repetition_from_history(fen, move_history)

    extras = extract_structure_extras(board)
    development = extract_development(board, move_history)
    tactical = extract_tactical_basics(
        board,
        verify=verify_tactics,
        chessgrammar_base_url=chessgrammar_base_url,
        chessgrammar_api_key=chessgrammar_api_key,
    )
    structure_tags = extract_structure_tags(
        board, {k: v for k, v in pawn.items() if k != "files"}, phase=phase_info["phase"]
    )

    result: dict[str, Any] = {
        "fen": board.fen(),
        "feature_extractor_version": FEATURE_EXTRACTOR_VERSION,
        "side_to_move": board_state["side_to_move"],
        "board_state": board_state,
        "game_phase": phase_info,
        "material": extract_material(board),
        "piece_safety": extract_piece_safety(board),
        "pawn_structure": {
            k: v for k, v in pawn.items() if k != "files"
        },
        "files": pawn["files"],
        "king_safety": extract_king_safety(board),
        "rook_activity": extract_rook_activity(board),
        "mobility": extract_mobility(board),
        "activity": extract_activity(board),
        "center": extract_center(board),
        "forcing_moves": extract_forcing_moves(board),
        "initiative": extract_initiative(board),
        "coordination": extract_coordination(board),
        "central_tension": extras["central_tension"],
        "space": extras["space"],
        "bad_bishops": extras["bad_bishops"],
        "overextended_pawns": extras["overextended_pawns"],
        "king_exposed": extras["king_exposed"],
        "development": development,
        "tactical_basics": tactical,
        "structure_tags": structure_tags,
        "history": {
            "move_history_supplied": bool(move_history),
            "ply": ply,
            "development": development.get("history_based"),
        },
    }
    return result


def _repetition_from_history(current_fen: str, moves: list[str]) -> bool | None:
    """
    Replay SAN/UCI moves from start; return whether current position is a
    threefold repetition. Returns None if replay fails.
    """
    try:
        board = chess.Board()
        for mv in moves:
            try:
                board.push_san(mv)
            except ValueError:
                board.push_uci(mv)
        # Compare normalized position (ignore clocks)
        if board.board_fen() != chess.Board(current_fen).board_fen():
            return None
        return board.is_repetition()
    except (ValueError, chess.IllegalMoveError, chess.AmbiguousMoveError):
        return None
