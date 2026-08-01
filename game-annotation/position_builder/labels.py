"""
Positional feature labels for the manual position builder.

Tactics (forks, skewers, pins, mates, forcing moves) are intentionally excluded.
Focus is on durable positional features: king safety, pawn structure, files,
rook activity, piece activity/mobility, material imbalances, phase, development.

Each label: {id, label, hint, params}. `params` is a list of qualifier fields the
UI renders when the label is selected (e.g. which file, which color, which square).
Groups map a doc.md section to its labels.
"""

from __future__ import annotations

# ---- reusable qualifier fields -------------------------------------------------
FILE = {"key": "file", "type": "select", "label": "File",
        "options": ["a", "b", "c", "d", "e", "f", "g", "h"]}
COLOR = {"key": "color", "type": "select", "label": "Color",
         "options": ["white", "black"]}
SQUARE = {"key": "square", "type": "text", "label": "Square", "placeholder": "e.g. d4"}


def _f():
    return dict(FILE)


def _c(label="Color"):
    d = dict(COLOR)
    d["label"] = label
    return d


def _s(label="Square"):
    d = dict(SQUARE)
    d["label"] = label
    return d


LABEL_GROUPS: list[dict] = [
    {
        "group": "King safety (§13)",
        "labels": [
            {"id": "king_kingside_castled", "label": "Kingside castled", "hint": "King on g-file with a pawn shield", "params": [_c("Which king")]},
            {"id": "king_queenside_castled", "label": "Queenside castled", "hint": "King on b/c-file with a pawn shield", "params": [_c("Which king")]},
            {"id": "king_uncastled_center", "label": "Uncastled / central king", "hint": "King still near d/e files", "params": [_c("Which king")]},
            {"id": "king_exposed", "label": "Exposed king", "hint": "Little cover, open lines toward the king", "params": [_c("Which king")]},
            {"id": "pawn_shield_intact", "label": "Intact pawn shield", "hint": "All expected shelter pawns present", "params": [_c("Which king")]},
            {"id": "pawn_shield_broken", "label": "Broken pawn shield", "hint": "One or more shelter pawns missing/advanced", "params": [_c("Which king")]},
            {"id": "open_file_near_king", "label": "Open file near king", "hint": "King's file or an adjacent file is open", "params": [_c("Which king"), _f()]},
            {"id": "semi_open_file_near_king", "label": "Semi-open file near king", "hint": "Half-open file next to the king", "params": [_c("Which king"), _f()]},
            {"id": "enemy_attackers_king_zone", "label": "Attackers in king zone", "hint": "Enemy pieces attack squares around the king", "params": [_c("King under attack")]},
        ],
    },
    {
        "group": "Pawn structure (§10)",
        "labels": [
            {"id": "isolated_pawn", "label": "Isolated pawn", "hint": "No friendly pawns on adjacent files", "params": [_c("Pawn color"), _f()]},
            {"id": "doubled_pawns", "label": "Doubled pawns", "hint": "Two same-color pawns on one file", "params": [_c("Pawn color"), _f()]},
            {"id": "tripled_pawns", "label": "Tripled pawns", "hint": "Three same-color pawns on one file", "params": [_c("Pawn color"), _f()]},
            {"id": "backward_pawn", "label": "Backward pawn", "hint": "Lagging pawn that cannot easily advance", "params": [_c("Pawn color"), _f()]},
            {"id": "passed_pawn", "label": "Passed pawn", "hint": "No enemy pawn can stop it on its file/adjacent", "params": [_c("Pawn color"), _s("Pawn square")]},
            {"id": "connected_passed_pawns", "label": "Connected passed pawns", "hint": "Two passers on adjacent files", "params": [_c("Pawn color")]},
            {"id": "protected_passed_pawn", "label": "Protected passed pawn", "hint": "Passer defended by another pawn", "params": [_c("Pawn color"), _s("Pawn square")]},
            {"id": "pawn_chain", "label": "Pawn chain", "hint": "Diagonal chain of mutually supporting pawns", "params": [_c("Pawn color")]},
            {"id": "hanging_pawns", "label": "Hanging pawns", "hint": "Adjacent pawn duo with no pawn support", "params": [_c("Pawn color")]},
            {"id": "pawn_majority_queenside", "label": "Queenside majority", "hint": "More pawns on a/b/c files", "params": [_c("Which side")]},
            {"id": "pawn_majority_kingside", "label": "Kingside majority", "hint": "More pawns on f/g/h files", "params": [_c("Which side")]},
            {"id": "pawn_islands", "label": "Multiple pawn islands", "hint": "Pawns split into separate groups", "params": [_c("Pawn color")]},
        ],
    },
    {
        "group": "Center (§17)",
        "labels": [
            {"id": "open_center", "label": "Open center", "hint": "No pawns on the d/e files", "params": []},
            {"id": "closed_center", "label": "Closed center", "hint": "Locked central pawn chains", "params": []},
            {"id": "central_tension", "label": "Central tension", "hint": "Central pawns can capture each other", "params": []},
            {"id": "space_advantage_white", "label": "White space advantage", "hint": "White pawns cramp black's half", "params": []},
            {"id": "space_advantage_black", "label": "Black space advantage", "hint": "Black pawns cramp white's half", "params": []},
        ],
    },
    {
        "group": "Files & rook activity (§11–§12)",
        "labels": [
            {"id": "open_file", "label": "Open file", "hint": "A file with no pawns of either color", "params": [_f()]},
            {"id": "semi_open_file", "label": "Semi-open file", "hint": "A file with only one side's pawns", "params": [_c("Open for"), _f()]},
            {"id": "rook_on_open_file", "label": "Rook on open file", "hint": "Rook controls a fully open file", "params": [_c("Rook color"), _f()]},
            {"id": "rook_on_seventh", "label": "Rook on 7th rank", "hint": "Rook on the enemy's second rank", "params": [_c("Rook color")]},
            {"id": "connected_rooks", "label": "Connected rooks", "hint": "Rooks defend each other with nothing between", "params": [_c("Rook color")]},
            {"id": "doubled_rooks", "label": "Doubled rooks", "hint": "Two rooks stacked on one file", "params": [_c("Rook color"), _f()]},
            {"id": "rook_behind_passed_pawn", "label": "Rook behind passed pawn", "hint": "Rook supports a passer from behind", "params": [_c("Rook color"), _f()]},
        ],
    },
    {
        "group": "Piece activity & mobility (§15–§16)",
        "labels": [
            {"id": "knight_outpost", "label": "Knight outpost", "hint": "Knight on a protected advanced square", "params": [_c("Knight color"), _s("Knight square")]},
            {"id": "knight_in_enemy_camp", "label": "Knight in enemy camp", "hint": "Knight deep in the opponent's half", "params": [_c("Knight color"), _s("Knight square")]},
            {"id": "bishop_long_diagonal", "label": "Bishop on long diagonal", "hint": "Bishop rakes an open long diagonal", "params": [_c("Bishop color"), _s("Bishop square")]},
            {"id": "bad_bishop", "label": "Bad bishop", "hint": "Bishop blocked by its own pawns", "params": [_c("Bishop color"), _s("Bishop square")]},
            {"id": "high_mobility_piece", "label": "High-mobility piece", "hint": "A piece with many available squares", "params": [_c("Piece color"), _s("Piece square")]},
            {"id": "low_mobility_piece", "label": "Low-mobility piece", "hint": "A piece with very few moves", "params": [_c("Piece color"), _s("Piece square")]},
            {"id": "trapped_piece", "label": "Trapped piece", "hint": "Piece with no safe squares", "params": [_c("Piece color"), _s("Piece square")]},
        ],
    },
    {
        "group": "Material & minor pieces (§8)",
        "labels": [
            {"id": "bishop_pair", "label": "Bishop pair", "hint": "One side has both bishops", "params": [_c("Which side")]},
            {"id": "opposite_colored_bishops", "label": "Opposite-colored bishops", "hint": "Bishops on different square colors", "params": []},
            {"id": "same_colored_bishops", "label": "Same-colored bishops", "hint": "Bishops on the same square color", "params": []},
            {"id": "material_advantage", "label": "Material advantage", "hint": "One side is up material", "params": [_c("Which side")]},
            {"id": "exchange_imbalance", "label": "Exchange imbalance", "hint": "Rook vs minor piece(s)", "params": [_c("Side with rook")]},
        ],
    },
    {
        "group": "Phase & development (§7, §14)",
        "labels": [
            {"id": "opening", "label": "Opening", "hint": "Early, most pieces undeveloped", "params": []},
            {"id": "middlegame", "label": "Middlegame", "hint": "Pieces developed, queens usually on", "params": []},
            {"id": "endgame", "label": "Endgame", "hint": "Few pieces, often no queens", "params": []},
            {"id": "well_developed", "label": "Well developed", "hint": "Minor pieces active off home squares", "params": [_c("Which side")]},
            {"id": "underdeveloped", "label": "Underdeveloped", "hint": "Minor pieces still at home", "params": [_c("Which side")]},
            {"id": "lead_in_development", "label": "Lead in development", "hint": "One side clearly ahead in development", "params": [_c("Side ahead")]},
        ],
    },
    {
        "group": "Piece safety (§9, non-tactical)",
        "labels": [
            {"id": "undefended_piece", "label": "Undefended piece", "hint": "A piece with no defenders", "params": [_c("Piece color"), _s("Piece square")]},
            {"id": "well_defended_piece", "label": "Well-defended piece", "hint": "A piece with multiple defenders", "params": [_c("Piece color"), _s("Piece square")]},
            {"id": "overextended_pawn", "label": "Overextended pawn", "hint": "An advanced pawn that is hard to support", "params": [_c("Pawn color"), _s("Pawn square")]},
        ],
    },
]


def all_label_ids() -> set[str]:
    return {lbl["id"] for grp in LABEL_GROUPS for lbl in grp["labels"]}


def params_for(label_id: str) -> list[dict]:
    for grp in LABEL_GROUPS:
        for lbl in grp["labels"]:
            if lbl["id"] == label_id:
                return lbl.get("params", [])
    return []
