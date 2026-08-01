"""Backward pawn: undefended + enemy blocks the one-step push (see features.py)."""

from chessapp.analysis.enrichment.chess_structure.features import extract_position_features


def test_user_fen_black_b7_backward_vs_c5() -> None:
    fen = "rnbqkb1r/1p2pp1p/2p2np1/p1Pp4/3P4/2N1P3/PP3PPP/R1BQKBNR w KQkq - 0 6"
    f = extract_position_features(fen)
    assert "b7" in f["backward_pawns_black"]


def test_not_backward_isolated_d4() -> None:
    fen = "8/8/8/8/3P4/8/8/8 w - - 0 1"
    f = extract_position_features(fen)
    assert "d4" not in f["backward_pawns_white"]


def test_not_backward_when_defended_even_if_e5_present() -> None:
    # c3 defends d4 → not backward (undefended is required).
    fen = "8/8/8/4p3/3P4/2P5/8/8 w - - 0 1"
    f = extract_position_features(fen)
    assert "d4" not in f["backward_pawns_white"]


def test_not_backward_same_file_chain() -> None:
    # e3 defends d4 on the same file.
    fen = "8/8/8/8/3P4/4P3/8/8 w - - 0 1"
    f = extract_position_features(fen)
    assert "d4" not in f["backward_pawns_white"]


def test_isolated_pawn_not_backward() -> None:
    # h4 isolated; g4 attacks h5 — still not backward (isolated excluded).
    fen = "rnbqkb1r/1p3p2/2p1pnp1/p1PpP3/3P2pP/2N5/PP3P2/R1BQKBNR b KQkq - 0 9"
    f = extract_position_features(fen)
    assert "h4" in f["isolated_pawns_white"]
    assert "h4" not in f["backward_pawns_white"]


def test_not_backward_with_same_file_pawn_behind() -> None:
    # g6 behind g4 on the g-file — g4 is not backward.
    fen = "rnbqkb1r/1p3p2/2p1pnp1/p1PpP3/3P2pP/2N5/PP3P2/R1BQKBNR b KQkq - 0 9"
    f = extract_position_features(fen)
    assert "g4" not in f["backward_pawns_black"]
