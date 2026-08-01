"""Shared helpers for chess_structure tests."""

from __future__ import annotations

import chess
import pytest

from chessapp.analysis.enrichment.chess_structure.classifiers import analyze_position, classify_structures
from chessapp.analysis.enrichment.chess_structure.features import extract_position_features


@pytest.fixture
def board_from_fen():
    def _make(fen: str) -> chess.Board:
        return chess.Board(fen)

    return _make


def features_for(fen: str) -> dict:
    return extract_position_features(fen)


def structure_ids_for(fen: str) -> set[str]:
    board = chess.Board(fen)
    return {h["id"] for h in classify_structures(board)}


def play_moves(moves: str) -> chess.Board:
    board = chess.Board()
    for token in moves.split():
        board.push_san(token)
    return board
