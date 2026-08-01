"""
Curated FEN corpus for manual review against doc.md feature categories.

Every FEN is:
  1. Legal (checked by validate.py via python-chess is_valid()).
  2. Semantically verified to actually exhibit its labeled feature
     (checked by verify_labels.py).

Do not edit a FEN without re-running verify_labels.py.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class FenCase:
    id: str
    label: str
    fen: str
    categories: list[str] = field(default_factory=list)
    notes: str = ""


# fmt: off
POSITIONS: list[FenCase] = [
    # --- §6 Basic position state ---
    FenCase("start", "Starting position", "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1",
            ["§6 board_state", "§7 opening", "§14 development"], "White to move, 20 legal moves, all castling rights"),
    FenCase("white_in_check", "White king in check", "rnb1kbnr/pppp1ppp/8/4p3/6Pq/5P2/PPPPP2P/RNBQKBNR w KQkq - 1 3",
            ["§6 board_state", "§13 king_safety"], "Black Qh4+ checks along h4-e1 diagonal (1.f3 e5 2.g4 Qh4+)"),
    FenCase("black_in_check", "Black king in check", "rnbqkbnr/ppppp1pp/5p2/7Q/4P3/8/PPPP1PPP/RNB1KBNR b KQkq - 1 2",
            ["§6 board_state"], "White Qh5+ checks the black king (1.e4 f6 2.Qh5+)"),
    FenCase("checkmate_back_rank", "Back-rank checkmate", "R5k1/5ppp/8/8/8/8/8/6K1 b - - 0 1",
            ["§6 board_state", "§19 forcing"], "Black to move is mated by Ra8; own pawns block escape"),
    FenCase("stalemate_kp", "Stalemate", "7k/5Q2/6K1/8/8/8/8/8 b - - 0 1",
            ["§6 board_state"], "Black to move has no legal move and is not in check"),
    FenCase("insufficient_material", "Insufficient material", "8/8/8/8/8/3k4/8/7K w - - 0 1",
            ["§6 board_state"], "King vs king only"),
    FenCase("castling_rights_lost", "No castling rights", "r3k2r/8/8/8/8/8/8/R3K2R w - - 0 1",
            ["§6 board_state", "§14 development"], "Rooks/kings on home squares but castling rights gone"),
    FenCase("en_passant_available", "En passant available", "rnbqkbnr/pp1p1ppp/8/2pPp3/8/8/PPP1PPPP/RNBQKBNR w KQkq c6 0 3",
            ["§6 board_state"], "After 1.d4 e5 2.d5 c5; white may play dxc6 e.p."),
    FenCase("halfmove_clock", "Halfmove clock at 50", "4k3/8/8/8/8/8/4P3/4K3 w - - 50 1",
            ["§6 board_state"], "Halfmove clock reached 50"),

    # --- §7 Game phase ---
    FenCase("phase_opening", "Opening phase", "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq e3 0 1",
            ["§7 game_phase"], "Full material, queens on, move 1"),
    FenCase("phase_middlegame", "Middlegame phase", "r1bq1rk1/2pnbppp/p2p1n2/1p2p3/3PP3/1BP2N1P/PP3PP1/RNBQR1K1 w - - 1 11",
            ["§7 game_phase", "§17 center"], "Ruy Lopez middlegame; both queens present, pieces developed"),
    FenCase("phase_endgame_no_queens", "Endgame (no queens)", "4k3/4r3/8/8/8/8/4R3/4K3 w - - 0 35",
            ["§7 game_phase"], "Only rooks and kings remain"),
    FenCase("phase_endgame_kp", "King & pawn endgame", "4k3/4p3/8/8/8/8/4P3/4K3 w - - 0 40",
            ["§7 game_phase", "§10 pawn_structure"], "Only kings and pawns"),

    # --- §8 Material ---
    FenCase("material_equal", "Equal material", "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1",
            ["§8 material"], "Symmetric material, diff 0"),
    FenCase("material_up_queen", "White up a queen", "4k3/8/8/8/8/8/8/4KQ2 w - - 0 1",
            ["§8 material"], "White has an extra queen (+900cp)"),
    FenCase("material_up_pawn", "White up one pawn", "4k3/8/8/8/8/8/4P3/4K3 w - - 0 1",
            ["§8 material"], "White has one pawn, black none (+100cp)"),
    FenCase("bishop_pair_white", "White bishop pair", "4k3/8/8/8/8/8/8/2B1KB2 w - - 0 1",
            ["§8 material", "§8 imbalances"], "White has two bishops, black none"),
    FenCase("opposite_bishops", "Opposite-colored bishops", "b3k3/8/8/8/8/8/8/2B1K3 w - - 0 1",
            ["§8 material", "§8 imbalances"], "White Bc1 (dark) vs black Ba8 (light)"),
    FenCase("same_color_bishops", "Same-colored bishops", "4k3/8/8/8/8/8/8/2B1K1b1 w - - 0 1",
            ["§8 material"], "White Bc1 and black Bg1 both on dark squares"),
    FenCase("rook_vs_two_minors", "Rook vs two minors", "4k3/8/8/8/8/2n5/1b6/4KR2 w - - 0 1",
            ["§8 material", "§8 imbalances"], "White rook vs black knight + bishop"),
    FenCase("exchange_advantage", "Exchange advantage", "4k3/8/8/8/8/8/4b3/4KR2 w - - 0 1",
            ["§8 material"], "White rook vs black bishop (exchange up)"),
    FenCase("queen_vs_rook", "Queen vs rook", "4k3/8/8/8/r7/8/8/4KQ2 w - - 0 1",
            ["§8 material"], "White queen vs black rook"),

    # --- §9 Piece safety ---
    FenCase("undefended_rook", "Undefended rook", "4k3/8/8/8/8/8/8/4K2R w - - 0 1",
            ["§9 piece_safety"], "White rook h1 has zero friendly defenders"),
    FenCase("hanging_queen", "Hanging queen", "4k3/8/8/8/8/8/8/3qK3 w - - 0 1",
            ["§9 piece_safety", "§22 tactical"], "Black queen d1 attacked by Ke1, undefended"),
    FenCase("defended_piece", "Attacked but defended", "4k3/8/3p4/4n3/3P4/8/8/4K3 w - - 0 1",
            ["§9 piece_safety"], "Black Ne5 attacked by d4 pawn, defended by d6 pawn"),
    FenCase("absolute_pin", "Absolute pin to king", "4k3/4n3/8/8/8/8/8/4R1K1 b - - 0 1",
            ["§9 piece_safety", "§22 tactical"], "Black Ne7 pinned to Ke8 by Re1"),
    FenCase("relative_pin_queen", "Relative pin to queen", "4k3/1q6/8/3n4/8/5B2/8/4K3 w - - 0 1",
            ["§9 piece_safety"], "Bf3 pins Nd5 against Qb7 (relative pin)"),
    FenCase("pawn_attacks_knight", "Pawn attacks knight", "4k3/8/8/3n4/4P3/8/8/4K3 w - - 0 1",
            ["§9 piece_safety"], "e4 pawn attacks the d5 knight (lower-value attacker)"),
    FenCase("knight_attacks_rook", "Knight attacks rook", "4k3/8/8/8/8/2n5/8/3R1K2 w - - 0 1",
            ["§9 piece_safety"], "Black Nc3 attacks the d1 rook"),
    FenCase("bishop_attacks_queen", "Bishop attacks queen", "3k3q/8/8/8/8/8/8/B3K3 w - - 0 1",
            ["§9 piece_safety"], "White Ba1 attacks the h8 queen along the long diagonal"),
    FenCase("loose_bishop", "Loose (undefended) bishop", "4k3/8/8/8/8/8/8/2B1K3 w - - 0 1",
            ["§9 piece_safety"], "White Bc1 has no defenders"),

    # --- §10 Pawn structure ---
    FenCase("pawn_inventory", "Mixed pawn files", "4k3/8/8/8/3pP3/2P5/PP3PP1/4K3 w - - 0 1",
            ["§10 pawn_structure"], "Several white and black pawn files occupied"),
    FenCase("doubled_pawns", "Doubled pawns", "4k3/8/8/8/8/2P5/2P5/4K3 w - - 0 1",
            ["§10 pawn_structure"], "Two white pawns on the c-file (c2, c3)"),
    FenCase("tripled_pawns", "Tripled pawns", "4k3/8/8/8/2p5/2p5/2p5/4K3 w - - 0 1",
            ["§10 pawn_structure"], "Three black pawns on the c-file"),
    FenCase("isolated_d4", "Isolated d-pawn", "4k3/8/8/8/3P4/8/8/4K3 w - - 0 1",
            ["§10 pawn_structure", "§23 structure_tags"], "No white pawns on c- or e-files"),
    FenCase("isolated_h7", "Isolated h-pawn", "4k3/7p/8/8/8/8/8/4K3 w - - 0 1",
            ["§10 pawn_structure"], "Black h7 isolated (no black g-pawn)"),
    FenCase("two_pawn_islands", "Two pawn islands", "4k3/8/8/8/8/8/PPP2PP1/4K3 w - - 0 1",
            ["§10 pawn_structure"], "White abc island + fg island"),
    FenCase("single_island", "Single pawn island", "4k3/pppppppp/8/8/8/8/PPPPPPPP/4K3 w - - 0 1",
            ["§10 pawn_structure"], "Each side has one connected pawn island"),
    FenCase("passed_a5", "Passed a-pawn", "4k3/8/8/P7/8/8/8/4K3 w - - 0 1",
            ["§10 pawn_structure"], "White a5 has no blockers on a- or b-files"),
    FenCase("passed_h2", "Passed h-pawn (black)", "4k3/8/8/8/8/8/7p/4K3 w - - 0 1",
            ["§10 pawn_structure"], "Black h2 passer, one step from promotion"),
    FenCase("connected_passed", "Connected passed pawns", "4k3/8/8/PP6/8/8/8/4K3 w - - 0 1",
            ["§10 pawn_structure"], "White a5 + b5 connected passers"),
    FenCase("supported_pawn", "Supported pawn", "4k3/8/8/8/3P4/2P5/8/4K3 w - - 0 1",
            ["§10 pawn_structure"], "c3 pawn supports d4"),
    FenCase("pawn_chain", "Pawn chain c3-d4-e5", "4k3/8/8/4P3/3P4/2P5/8/4K3 w - - 0 1",
            ["§10 pawn_structure"], "Diagonal chain: c3 supports d4 supports e5"),
    FenCase("qs_majority_white", "Queenside majority", "4k3/pp5p/8/8/8/8/PPP4P/4K3 w - - 0 1",
            ["§10 pawn_structure"], "White 3 vs black 2 on the queenside (a,b,c)"),
    FenCase("ks_majority_black", "Kingside majority (black)", "4k3/ppp2ppp/8/8/8/8/PPP3P1/4K3 w - - 0 1",
            ["§10 pawn_structure"], "Black 3 vs white 1 on the kingside (f,g,h)"),
    FenCase("open_center", "Open center", "4k3/8/8/8/8/8/8/4K3 w - - 0 1",
            ["§10 pawn_structure", "§17 center"], "No pawns on the d- or e-files"),
    FenCase("closed_center", "Closed center (KID lock)", "4k3/8/3p4/3Pp3/4P3/8/8/4K3 w - - 0 1",
            ["§10 pawn_structure", "§17 center"], "Locked chains: white d5/e4 vs black d6/e5"),
    FenCase("center_tension", "Central pawn tension", "4k3/8/8/4p3/3P4/8/8/4K3 w - - 0 1",
            ["§10 pawn_structure", "§17 center"], "White d4 can capture black e5"),
    FenCase("locked_french_center", "Locked French center", "4k3/8/4p3/3pP3/3P4/8/8/4K3 w - - 0 1",
            ["§10 pawn_structure"], "French structure: white d4/e5 vs black d5/e6"),
    FenCase("backward_pawn_candidate", "Backward pawn candidate", "4k3/8/8/8/2PpP3/3P4/8/4K3 w - - 0 1",
            ["§10 pawn_structure"], "White d3 lags behind c4/e4 neighbors, blocked by black d4"),
    FenCase("hanging_pawns", "Hanging pawns c4+d4", "4k3/8/8/8/2PP4/8/8/4K3 w - - 0 1",
            ["§10 pawn_structure", "§23 structure_tags"], "Adjacent c4/d4 duo with no supporting pawns"),

    # --- §11 Files ---
    FenCase("open_c_file", "Open c-file", "4k3/8/8/8/8/8/8/2R1K3 w - - 0 1",
            ["§11 files", "§12 rook_activity"], "No pawns of either color on the c-file"),
    FenCase("semi_open_e_white", "White semi-open e-file", "4k3/ppppp3/8/8/8/8/P7/4K3 w - - 0 1",
            ["§11 files"], "Only black pawn on the e-file"),
    FenCase("semi_open_f_black", "Black semi-open f-file", "4k3/8/8/8/8/8/5P2/4K3 w - - 0 1",
            ["§11 files"], "Only white pawn on the f-file"),
    FenCase("open_and_semi", "Open + semi-open files", "4k3/2p5/8/8/8/8/P7/4K3 w - - 0 1",
            ["§11 files"], "e-file fully open; c-file white-semi-open"),

    # --- §12 Rook activity ---
    FenCase("rook_on_open_file", "Rook on open file", "4k3/8/8/8/8/8/8/2R1K3 w - - 0 1",
            ["§12 rook_activity"], "White rook on the open c-file"),
    FenCase("rook_on_semi_open", "Rook on semi-open file", "4k3/2p5/8/8/8/8/8/2R1K3 w - - 0 1",
            ["§12 rook_activity"], "White rook on the c-file (only black pawn present)"),
    FenCase("rook_seventh", "Rook on 7th rank", "4k3/pp5R/8/8/8/8/8/4K3 w - - 0 1",
            ["§12 rook_activity", "§16 activity"], "White Rh7 rakes the 7th rank"),
    FenCase("rook_behind_passed", "Rook behind passed pawn", "4k3/8/8/P7/R7/8/8/4K3 w - - 0 1",
            ["§12 rook_activity"], "White Ra4 behind the a5 passer"),
    FenCase("connected_rooks", "Connected rooks", "4k3/8/8/8/8/8/4K3/R6R w - - 0 1",
            ["§12 rook_activity", "§21 coordination"], "Ra1 and Rh1 defend each other, nothing between"),
    FenCase("doubled_rooks", "Doubled rooks", "4k3/8/8/8/8/8/2R5/2R1K3 w - - 0 1",
            ["§12 rook_activity", "§21 coordination"], "White rooks doubled on the c-file (c1, c2)"),
    FenCase("rook_trapped", "Rook blocked by own pawns", "4k3/8/8/8/8/8/PP6/R3K3 w - - 0 1",
            ["§12 rook_activity", "§16 activity"], "Ra1 has no vertical moves (a2 pawn blocks)"),

    # --- §13 King safety ---
    FenCase("king_g1_castled", "Kingside castled king", "4k3/8/8/8/8/8/5PPP/6K1 w - - 0 1",
            ["§13 king_safety"], "White Kg1 with intact f2/g2/h2 shield"),
    FenCase("king_c1_queenside", "Queenside castled king", "4k3/8/8/8/8/8/PPP5/2K5 w - - 0 1",
            ["§13 king_safety"], "White Kc1 with a2/b2/c2 shield"),
    FenCase("king_g8_black", "Black kingside king", "6k1/5ppp/8/8/8/8/8/4K3 w - - 0 1",
            ["§13 king_safety"], "Black Kg8 with f7/g7/h7 shield"),
    FenCase("exposed_king", "Exposed castled king", "4k3/8/8/8/7q/8/5PP1/6K1 w - - 0 1",
            ["§13 king_safety"], "Kg1 missing h-pawn; Qh4 attacks the open h-file"),
    FenCase("king_zone_attacks", "Enemy in king zone", "4k3/8/8/8/5b2/8/5PP1/6K1 w - - 0 1",
            ["§13 king_safety"], "Black Bf4 attacks h2 in the white king zone"),
    FenCase("pawn_cover_missing", "Missing pawn cover", "4k3/8/8/8/8/8/6P1/6K1 w - - 0 1",
            ["§13 king_safety"], "Kg1 shield has only g2 (f/h pawns gone)"),
    FenCase("uncastled_king", "Uncastled central king", "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1",
            ["§13 king_safety", "§14 development"], "White king still on e1"),
    FenCase("central_king_mg", "Central king in middlegame", "r1bqk2r/ppp2ppp/2np1n2/2b1p3/2B1P3/2NP1N2/PPP2PPP/R1BQK2R w KQkq - 0 6",
            ["§13 king_safety", "§7 game_phase"], "White king uncastled on e1 with queens on"),
    FenCase("open_file_near_king", "Open file near king", "4k3/8/8/8/8/8/5P1P/6K1 w - - 0 1",
            ["§13 king_safety", "§11 files"], "g-file (king's file) has no pawns"),
    FenCase("semi_open_g_near_king", "Semi-open file near king", "4k3/8/8/8/8/6p1/5P1P/6K1 w - - 0 1",
            ["§13 king_safety"], "g-file near Kg1 is white-semi-open (only black g3)"),
    FenCase("legal_checks_white", "Checking move available", "4k3/8/8/8/8/8/8/R3K3 w - - 0 1",
            ["§13 king_safety", "§19 forcing"], "White can play Ra8+"),
    FenCase("double_check", "Double check", "4k3/8/3N4/8/8/8/8/4RK2 b - - 0 1",
            ["§13 king_safety", "§22 tactical"], "Black Ke8 checked by both Re1 and Nd6"),

    # --- §14 Development ---
    FenCase("undeveloped_minors", "Undeveloped minors", "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1",
            ["§14 development"], "All minors on their home squares"),
    FenCase("developed_minors", "Developed minors", "r1bqkb1r/pppp1ppp/2n2n2/8/3P4/2N1PN2/PPP2PPP/R1BQKB1R w KQkq - 0 5",
            ["§14 development"], "White Nc3 and Nf3 developed off home squares"),
    FenCase("blocked_bishop", "Blocked bishop", "4k3/8/8/8/8/8/1P1P4/2B1K3 w - - 0 1",
            ["§14 development"], "Bc1 hemmed in by b2 and d2 pawns (zero moves)"),
    FenCase("castling_rights_intact", "Castling rights intact", "r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1",
            ["§14 development"], "Both sides retain all castling rights"),

    # --- §15 Mobility ---
    FenCase("high_mobility_queen", "High queen mobility", "4k3/8/8/8/3Q4/8/8/4K3 w - - 0 1",
            ["§15 mobility"], "Central Qd4 reaches many squares"),
    FenCase("low_mobility_knight", "Low knight mobility", "4k3/8/8/8/8/8/8/N3K3 w - - 0 1",
            ["§15 mobility", "§16 activity"], "Corner Na1 has only 2 moves"),
    FenCase("blocked_rook_mobility", "Blocked rook (zero moves)", "4k3/8/8/8/8/8/P7/RN2K3 w - - 0 1",
            ["§15 mobility"], "Ra1 boxed in by a2 pawn and Nb1"),

    # --- §16 Activity ---
    FenCase("knight_enemy_territory", "Knight in enemy camp", "4k3/8/8/3N4/8/8/8/4K3 w - - 0 1",
            ["§16 activity"], "White Nd5 sits deep in black's half"),
    FenCase("bishop_long_diagonal", "Bishop on long diagonal", "4k3/8/8/8/8/8/1B6/4K3 w - - 0 1",
            ["§16 activity"], "Bb2 rakes the a1-h8 long diagonal"),
    FenCase("queen_exposed", "Exposed central queen", "4k3/8/8/3Q4/8/8/8/4K3 w - - 0 1",
            ["§16 activity"], "Qd5 centralized and undefended"),

    # --- §17 Center ---
    FenCase("center_d4_occupied", "Central pawn on d4", "4k3/8/8/8/3P4/8/8/4K3 w - - 0 1",
            ["§17 center"], "White pawn occupies the d4 central square"),
    FenCase("center_knight_outpost", "Knight controls center", "4k3/8/8/3N4/8/8/8/4K3 w - - 0 1",
            ["§17 center"], "Nd5 controls central/advanced squares"),

    # --- §18 Space ---
    FenCase("white_space_advantage", "White space advantage", "4k3/8/4PP2/8/8/8/8/4K3 w - - 0 1",
            ["§18 space"], "White e6/f6 pawns occupy black's half"),
    FenCase("black_space_advantage", "Black space advantage", "4k3/8/8/8/8/pppp4/8/4K3 w - - 0 1",
            ["§18 space"], "Black a3-d3 pawns occupy white's half"),
    FenCase("cramped_white", "Cramped pawns", "4k3/8/8/8/8/PPPPPPPP/8/4K3 w - - 0 1",
            ["§18 space"], "All white pawns still on the third rank"),

    # --- §19 Forcing moves ---
    FenCase("mate_in_one", "Mate in one", "6k1/5ppp/8/8/8/8/5PPP/R5K1 w - - 0 1",
            ["§19 forcing", "§22 tactical"], "White plays Ra8# (back-rank mate)"),
    FenCase("capture_available", "Capture available", "4k3/8/8/8/3n4/8/3Q4/4K3 w - - 0 1",
            ["§19 forcing"], "White can play Qxd4"),
    FenCase("promotion_available", "Promotion available", "7k/5P2/8/8/8/8/8/4K3 w - - 0 1",
            ["§19 forcing"], "White pawn promotes with f8=Q"),
    FenCase("discovered_check", "Discovered check available", "4k3/8/8/8/4N3/8/8/4R1K1 w - - 0 1",
            ["§19 forcing", "§22 tactical"], "Any Ne4 move unmasks Re1-e8+"),

    # --- §20 Initiative ---
    FenCase("white_many_checks", "Multiple checks available", "6k1/5ppp/8/5N2/8/8/8/3Q2K1 w - - 0 1",
            ["§20 initiative"], "White has both Nh6+ and Qd8+"),
    FenCase("attack_on_queen", "Attack on enemy queen", "3k4/8/8/q6R/8/8/8/4K3 w - - 0 1",
            ["§20 initiative"], "White Rh5 attacks the black queen on a5"),
    FenCase("loose_piece_attack", "Attack on loose rook", "4k3/8/8/7r/8/8/8/4K2R w - - 0 1",
            ["§20 initiative"], "White Rh1 attacks the undefended black rook h5"),

    # --- §21 Coordination ---
    FenCase("queen_bishop_battery", "Queen-bishop battery", "4k3/8/8/8/8/2B5/1Q6/4K3 w - - 0 1",
            ["§21 coordination"], "Qb2 behind Bc3 on the a1-h8 diagonal"),
    FenCase("queen_rook_battery", "Queen-rook battery", "4k3/8/8/8/8/8/8/R5QK w - - 0 1",
            ["§21 coordination"], "Ra1 and Qg1 aligned on the first rank"),
    FenCase("shared_target", "Two attackers on one piece", "4k3/4n3/8/8/1B6/8/4Q3/4K3 w - - 0 1",
            ["§21 coordination"], "Both Bb4 and Qe2 attack the e7 knight"),
    FenCase("defended_knight", "Piece defended twice", "4k3/8/3p1p2/4n3/8/8/8/4K3 w - - 0 1",
            ["§21 coordination"], "Black Ne5 defended by both d6 and f6 pawns"),

    # --- §22 Tactical basics ---
    FenCase("fork_candidate", "Knight fork available", "k3r3/8/8/3N4/8/8/8/6K1 w - - 0 1",
            ["§22 tactical"], "Nc7+ forks the a8 king and e8 rook"),
    FenCase("skewer_candidate", "Skewer available", "7q/8/8/8/7k/K7/8/R7 w - - 0 1",
            ["§22 tactical"], "Rh1+ skewers Kh4 to the h8 queen"),
    FenCase("discovered_attack", "Discovered attack on queen", "k3q3/8/8/8/4N3/8/8/4R1K1 w - - 0 1",
            ["§22 tactical"], "Any Ne4 move unmasks Re1 attacking Qe8"),

    # --- §23 Structure tags (raw shapes) ---
    FenCase("iqp_shape", "IQP shape (isolated d4)", "4k3/8/8/8/3P4/8/8/4K3 w - - 0 1",
            ["§23 structure_tags", "§10 pawn_structure"], "Isolated white d-pawn"),
    FenCase("carlsbad_shape", "Carlsbad structure", "4k3/pp2pppp/2p5/3p4/3P4/8/PP2PPPP/4K3 w - - 0 1",
            ["§23 structure_tags"], "White d4 vs black c6/d5, white c-pawn traded"),
    FenCase("stonewall_shape", "Stonewall structure", "4k3/8/8/8/3P1P2/4P3/8/4K3 w - - 0 1",
            ["§23 structure_tags"], "White d4/e3/f4 stonewall triangle"),

    # --- Edge cases ---
    FenCase("corner_king", "King in corner", "7k/8/8/8/8/8/8/7K w - - 0 1",
            ["§13 king_safety"], "Kings on h1/h8 corners (small king zone)"),
    FenCase("baseline_start", "Baseline start position", "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1",
            ["§6 board_state"], "Sanity baseline"),
    FenCase("promotion_race", "Promotion one step away", "4k3/7P/8/8/8/8/8/5K2 w - - 0 1",
            ["§10 pawn_structure", "§19 forcing"], "White h7 promotes next move"),
    FenCase("zugzwang_like", "King & pawn opposition", "8/8/8/8/8/5k2/3P4/4K3 w - - 0 1",
            ["§7 game_phase"], "Simple KP endgame with kings and one pawn"),
]
# fmt: on


def by_category() -> dict[str, list[FenCase]]:
    grouped: dict[str, list[FenCase]] = {}
    for case in POSITIONS:
        for cat in case.categories:
            grouped.setdefault(cat, []).append(case)
    return grouped
