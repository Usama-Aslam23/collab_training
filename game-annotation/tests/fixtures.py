"""Curated golden FENs for thorough feature-extractor tests."""

from __future__ import annotations

from tests.submissions_loader import load_submissions

STARTING_FEN = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"

# Isolated white d-pawn (IQP shape); no enemy pawns on c/d/e ahead.
ISOLATED_D4 = "4k3/8/8/8/3P4/8/8/4K3 w - - 0 1"

# Doubled white c-pawns
DOUBLED_C = "4k3/8/8/8/8/2P5/2P5/4K3 w - - 0 1"

# Passed white a-pawn (no black pawns on a/b)
PASSED_A5 = "4k3/8/8/P7/8/8/8/4K3 w - - 0 1"

# Connected passed pawns a5+b5
CONNECTED_PASSED = "4k3/8/8/PP6/8/8/8/4K3 w - - 0 1"

# Pawn chain c3 supports d4
CHAIN_C3_D4 = "4k3/8/8/8/3P4/2P5/8/4K3 w - - 0 1"

# Open e-file (no pawns on e), semi-open for white on c (black has c7)
OPEN_AND_SEMI = "4k3/2p5/8/8/8/8/P7/4K3 w - - 0 1"

# Locked French-style center: white e5 vs black d5
LOCKED_CENTER = "4k3/8/8/3pP3/8/8/8/4K3 w - - 0 1"

# Black queen hanging on d1, attacked by white king, undefended
HANGING_QUEEN = "4k3/8/8/8/8/8/8/3qK3 w - - 0 1"

# Absolute pin: white rook on e1 pins black knight on e7 to king on e8
PINNED_KNIGHT = "4k3/4n3/8/8/8/8/8/4R1K1 b - - 0 1"

# Castled white king with missing h-pawn; black queen attacks h2/g2 zone
EXPOSED_KING = "4k3/8/8/8/7q/8/5PP1/6K1 w - - 0 1"

# Intact castled kingside
INTACT_CASTLED = "4k3/8/8/8/8/8/5PPP/6K1 w - - 0 1"

# Rook on open c-file
ROOK_OPEN_C = "4k3/8/8/8/8/8/8/2R1K3 w - - 0 1"

# Connected white rooks on first rank (king not between them)
CONNECTED_ROOKS = "4k3/8/8/8/8/8/4K3/R6R w - - 0 1"

# Bishop pair for white, none for black
BISHOP_PAIR = "4k3/8/8/8/8/8/8/2B1KB2 w - - 0 1"

# Opposite-colored bishops: white light-square B on c1 (dark? c1 is dark), 
# c1 is dark square; black bishop on c8 is light? 
# c1: file 2 + rank 0 = even = light in some conventions.
# White Bc1, Black Bf8 — check colors: c1=(2+0)%2=0, f8=(5+7)%2=0 same.
# White Bc1 (0), Black Bd8: d8=(3+7)%2=0 same.
# White Bb2: b2=(1+1)%2=0; Black Ba7: a7=(0+6)%2=0.
# Light/dark: a1 is dark in chess. square (file+rank)%2: a1=0+0=0.
# White bishop on c1: 2+0=2%2=0; black on a8: 0+7=7%2=1 → opposite.
OPPOSITE_BISHOPS = "b3k3/8/8/8/8/8/8/2B1K3 w - - 0 1"

# Central white king with queens still on board (middlegame-like material)
CENTRAL_KING = "rnbq1bnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"
# Actually white king still e1 — that's central. But phase may be opening.
# Use fewer undeveloped pieces + higher fullmove:
CENTRAL_KING_MG = "r1bq1rk1/pppp1ppp/2n2n2/2b1p3/2B1P3/2N2N2/PPPP1PPP/R1BQK2R w KQ - 6 6"

# Endgame: kings + pawns only
ENDGAME_KP = "4k3/4p3/8/8/8/8/4P3/4K3 w - - 0 40"

# Mate in one: white to play Qh7#
MATE_IN_ONE = "6k1/5ppp/8/8/8/8/5PPP/4Q1K1 w - - 0 1"

# Pawn islands: white pawns on a2,b2,c2 and f2,g2 → 2 islands
TWO_ISLANDS = "4k3/8/8/8/8/8/PPP2PP1/4K3 w - - 0 1"

# Queenside majority white 3 vs black 2
QS_MAJORITY = "4k3/pp5p/8/8/8/8/PPP4P/4K3 w - - 0 1"

# Center control: white pawn d4 occupied
CENTER_D4 = "4k3/8/8/8/3P4/8/8/4K3 w - - 0 1"

# Manual FENs from position_builder/submissions.jsonl (primary coverage lives in
# tests/test_submissions.py — this map is for direct imports in unit tests).
SUBMISSION_FENS: dict[str, str] = {s.id: s.fen for s in load_submissions()}

