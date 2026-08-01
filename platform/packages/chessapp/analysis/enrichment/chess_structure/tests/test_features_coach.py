"""Coach-facing position feature summaries."""

from chessapp.analysis.enrichment.chess_structure.coach_payload import build_pawn_structure_payload
from chessapp.analysis.enrichment.chess_structure.features import extract_position_features
from chessapp.analysis.enrichment.chess_structure.features_coach import (
    compact_position_features,
    summarize_position_features,
)


def test_compact_and_summary_isolated_pawn() -> None:
    # White isolated d-pawn: no white pawns on c/e files
    fen = "8/8/8/3p4/8/8/8/8 w - - 0 1"
    raw = extract_position_features(fen)
    compact = compact_position_features(raw)
    assert "isolated_pawns_white" in compact
    summary = summarize_position_features(raw)
    assert any("isolated" in line.lower() for line in summary)


def test_build_pawn_structure_payload_includes_position_features() -> None:
    fen = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"
    payload = build_pawn_structure_payload(fen, query="plan")
    assert "position_features" in payload
    pf = payload["position_features"]
    assert "compact" in pf
    assert isinstance(pf["summary"], list)
    assert "isolated_pawns" in pf["glossary"]
