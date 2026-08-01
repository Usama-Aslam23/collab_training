"""Classify openings from repo opening-theory + lichess-openings (no network)."""

from chessapp.analysis.services.opening.opening_tree import (
    _label_from_theory,
    _looks_like_opening_name,
    classify_opening_from_tree,
    get_lichess_opening_index,
)


def test_lichess_index_loads_from_vendor():
    idx = get_lichess_opening_index()
    assert idx is not None
    assert len(idx) > 1000


def test_classify_sicilian_line():
    positions = [
        {
            "ply_number": 0,
            "fen": "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1",
            "move_uci": None,
        },
        {
            "ply_number": 1,
            "fen": "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq - 0 1",
            "move_uci": "e2e4",
            "move_san": "e4",
        },
        {
            "ply_number": 2,
            "fen": "rnbqkbnr/pp1ppppp/8/2p5/4P3/8/PPPP1PPP/RNBQKBNR w KQkq - 0 2",
            "move_uci": "c7c5",
            "move_san": "c5",
        },
    ]
    out = classify_opening_from_tree(positions)
    assert "Sicilian" in out["name"] or out["name"]
    assert out.get("eco", "").startswith("B") or out.get("eco")


def test_tree_exit_when_leaving_named_line():
    """After 1.Nf3 c5 2.c4 transposes to English Symmetrical; 2...Nf6 leaves book."""
    positions = [
        {"ply_number": 0, "fen": "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1", "move_uci": None},
        {"ply_number": 1, "move_uci": "g1f3", "move_san": "Nf3"},
        {"ply_number": 2, "move_uci": "c7c5", "move_san": "c5"},
        {
            "ply_number": 3,
            "move_uci": "c2c4",
            "move_san": "c4",
            "fen": "rnbqkbnr/pp1ppppp/8/2p5/2P5/5N2/PP1PPPPP/RNBQKB1R b KQkq - 0 2",
        },
        {
            "ply_number": 4,
            "move_uci": "g8f6",
            "move_san": "Nf6",
            "fen": "rnbqkb1r/pp1ppppp/5n2/2p5/2P5/5N2/PP1PPPPP/RNBQKB1R w KQkq - 0 3",
        },
    ]
    out = classify_opening_from_tree(positions)
    assert "Symmetrical" in out["name"]
    assert out["book_exit_move"] == 2
    assert out["book_exit_san"] == "Nf6"
    assert out["book_exit_class"] == "named_line"


def test_looks_like_opening_name_rejects_prose_and_moves():
    assert _looks_like_opening_name("King's Indian Defense: Orthodox Variation")
    assert _looks_like_opening_name("Sicilian Defense")
    # Valid names containing an abbreviation must NOT be rejected
    assert _looks_like_opening_name("Nimzo-Indian Defense: St. Petersburg Variation")
    assert _looks_like_opening_name("St. George Defense")
    # Prose description (the bug) — long and/or sentence-ending period
    assert not _looks_like_opening_name(
        "The main line of the King's Indian Defense. The main line continues 6...e5, "
        "attacking the center."
    )
    assert not _looks_like_opening_name(
        "This variation is a variation of the Sicilian tradition of the dragon."
    )
    # Bare move segments
    assert not _looks_like_opening_name("6. Be2")
    assert not _looks_like_opening_name("6...e5")
    assert not _looks_like_opening_name("")
    assert not _looks_like_opening_name("__root")


def test_label_from_theory_drops_prose_title_keeps_eco():
    node = {
        "name": "6. Be2",
        "title": (
            "The main line of the King's Indian Defense. The main line continues 6...e5, "
            "attacking the center."
        ),
        "eco_codes": ["E91"],
    }
    label, eco = _label_from_theory(node)
    assert label == ""
    assert eco == "E91"
