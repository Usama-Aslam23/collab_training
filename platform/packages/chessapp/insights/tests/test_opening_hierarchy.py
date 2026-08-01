"""Opening name hierarchy parsing."""

from chessapp.insights.opening_hierarchy import (
    build_canonical_opening,
    build_opening_tree_variation_rows,
    normalize_opening_name,
    parse_opening_hierarchy,
    path_without_redundant_short,
)


def test_sicilian_yugoslav_path() -> None:
    name = "Sicilian Defense: Dragon Variation, Yugoslav Attack, Czerniak Variation"
    path = parse_opening_hierarchy(name)
    assert path[0] == "Sicilian"
    assert path[1] == "Sicilian Defense"
    assert "Dragon Variation" in path[2]
    assert path[-1] == name


def test_single_root_opening() -> None:
    assert parse_opening_hierarchy("Italian Game") == ["Italian", "Italian Game"]


def test_build_canonical_opening() -> None:
    canon = build_canonical_opening(
        "Sicilian Defense: Dragon Variation, Yugoslav Attack",
        "B76",
    )
    assert canon["eco"] == "B76"
    assert canon["family"] == "Sicilian Defense"
    assert "Dragon" in (canon.get("variation_label") or canon.get("name") or "")


def test_normalize_chesscom_equals_wrapped() -> None:
    raw = "= Sicilian Defense, Dragon Variation, Yugoslav Attack ="
    assert normalize_opening_name(raw) == "Sicilian Defense: Dragon Variation, Yugoslav Attack"


def test_normalize_chesscom_dash_separator() -> None:
    raw = "= Sicilian - Staunton-Cochrane variation (English variation) ="
    assert normalize_opening_name(raw) == "Sicilian: Staunton-Cochrane variation (English variation)"


def test_reject_commentary_as_opening() -> None:
    assert normalize_opening_name("White still isn't winning a tempo, but trading pawns!") == ""


def test_path_without_redundant_short() -> None:
    path = parse_opening_hierarchy("Sicilian Defense")
    assert path[:2] == ["Sicilian", "Sicilian Defense"]
    assert path_without_redundant_short(path) == ["Sicilian Defense"]


def test_build_opening_tree_variation_rows_rolls_up_small_samples() -> None:
    from chessapp.insights.performance_query import _Agg

    root = "Queen's Gambit Declined"
    aggs = {
        root: _Agg(),
        "Queen's Gambit Declined: Modern Variation": _Agg(),
        "Queen's Gambit Declined: Albin Countergambit": _Agg(),
    }
    for _ in range(6):
        aggs[root].add(bucket="win", accuracy=90.0, mc={})
    for _ in range(2):
        aggs["Queen's Gambit Declined: Modern Variation"].add(bucket="loss", accuracy=85.0, mc={})
    aggs["Queen's Gambit Declined: Albin Countergambit"].add(bucket="loss", accuracy=80.0, mc={})

    rows = build_opening_tree_variation_rows(root, aggs, min_games=3)
    labels = [r.get("display_label") or r.get("variation_label") for r in rows]
    assert "Main line" in labels
    assert "Other variations" in labels
    assert sum(int(r["games"]) for r in rows) == 9
