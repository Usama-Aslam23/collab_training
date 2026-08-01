"""Canonical opening identity resolution."""

from chessapp.insights.opening_identity import (
    UNRESOLVED_FAMILY,
    is_opening_family,
    is_variation_fragment,
    opening_tree_keys,
    resolve_opening_identity,
    split_lichess_name,
    variation_label_for_display,
)


def test_variation_fragment_not_family() -> None:
    assert is_variation_fragment("Raphael Variation")
    assert is_variation_fragment("Rubinstein Variation")
    assert not is_variation_fragment("Queen's Gambit Declined")
    assert is_opening_family("Queen's Gambit Declined")


def test_split_lichess_name() -> None:
    family, tail = split_lichess_name("Queen's Gambit Declined: Raphael Variation")
    assert family == "Queen's Gambit Declined"
    assert tail == "Raphael Variation"


def test_resolve_qualified_pgn_name() -> None:
    canon = resolve_opening_identity(
        name="Raphael Variation",
        pgn_name="Queen's Gambit Declined: Raphael Variation",
    )
    assert canon["family"] == "Queen's Gambit Declined"
    assert "Raphael" in (canon.get("variation_label") or "")
    assert canon["resolved"] is True


def test_variation_label_for_display() -> None:
    family = "Queen's Gambit Declined"
    leaf = "Queen's Gambit Declined: Raphael Variation"
    assert variation_label_for_display(family, leaf) == "Raphael Variation"
    assert variation_label_for_display(family, family) == "Main line"


def test_same_line_different_spelling_snaps_to_catalog() -> None:
    """Chess.com comma style and Lichess colon style must resolve to one catalog name."""
    a = resolve_opening_identity(
        name="Sicilian Defense, Dragon Variation, Yugoslav Attack",
        eco="B77",
    )
    b = resolve_opening_identity(
        name="Sicilian Defense: Dragon Variation, Yugoslav Attack",
        eco="B77",
    )
    assert a.get("catalog_uci")
    assert a["catalog_uci"] == b["catalog_uci"]
    assert a["name"] == b["name"]


def test_finalize_opening_insight_uses_catalog_uci() -> None:
    from chessapp.insights.opening_identity import finalize_opening_insight

    raw = {
        "name": "Sicilian Defense, Dragon Variation",
        "eco": "B70",
        "catalog_uci": "e2e4 c7c5 g1f3 b8c6 f1c4 g8f6 d2d3",
    }
    out = finalize_opening_insight(raw)
    assert out["name"].startswith("Sicilian Defense")
    assert out.get("catalog_uci") == raw["catalog_uci"]
    assert ":" in out["name"]


def test_fragment_without_context_is_unresolved() -> None:
    canon = resolve_opening_identity(name="Rubinstein Variation")
    assert canon["family"] == UNRESOLVED_FAMILY
    assert canon["resolved"] is False


def test_ambiguous_fragment_not_guessed() -> None:
    canon = resolve_opening_identity(name="Raphael Variation")
    assert canon["family"] == UNRESOLVED_FAMILY
    assert canon["resolved"] is False
def test_opening_tree_keys_from_canonical() -> None:
    snap = {
        "canonical_opening": {
            "family": "Slav Defense",
            "leaf_key": "Slav Defense",
            "variation": None,
            "resolved": True,
        }
    }
    assert opening_tree_keys(snap, None) == ("Slav Defense", "Slav Defense")
