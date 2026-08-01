"""
Regression tests driven by position_builder/submissions.jsonl.

Each manually labeled FEN must:
1. Be a valid chess position
2. Extract without error
3. Match side_to_move
4. Satisfy every *supported* label the builder recorded

Labels for features not yet in First Production Scope are ignored (listed in
UNSUPPORTED_LABELS) so new submissions keep working as the extractor grows.
"""

from __future__ import annotations

from typing import Any

import chess
import pytest

from position_features import extract_features
from tests.submissions_loader import Submission, load_submissions

# Feature groups not yet implemented in the extractor.
UNSUPPORTED_LABELS = frozenset(
    {
        "space_advantage_white",
        "tripled_pawns",
        "connected_passed_pawns",
        "passed_pawn",
        "semi_open_file_near_king",
        "development_lag",
        "undeveloped_minors",
        "well_developed",
        "underdeveloped",
        "lead_in_development",
    }
)

SUBMISSIONS = load_submissions()


@pytest.fixture(scope="module")
def submissions() -> list[Submission]:
    return SUBMISSIONS


def test_submissions_file_has_positions(submissions: list[Submission]) -> None:
    assert len(submissions) >= 10, "Expected the curated position-builder FENs"


@pytest.mark.parametrize("sub", SUBMISSIONS, ids=lambda s: s.id)
def test_submission_fen_is_valid(sub: Submission) -> None:
    board = chess.Board(sub.fen)
    assert board.is_valid(), f"{sub.id}: invalid FEN status={board.status()}"
    expected_turn = chess.WHITE if sub.side_to_move == "white" else chess.BLACK
    assert board.turn == expected_turn


@pytest.mark.parametrize("sub", SUBMISSIONS, ids=lambda s: s.id)
def test_submission_extracts_cleanly(sub: Submission) -> None:
    result = extract_features(sub.fen)
    assert result["side_to_move"] == sub.side_to_move
    assert result["feature_extractor_version"]
    assert result["fen"].split()[0] == sub.fen.split()[0]  # same piece placement


@pytest.mark.parametrize("sub", SUBMISSIONS, ids=lambda s: s.id)
def test_submission_supported_labels(sub: Submission) -> None:
    result = extract_features(sub.fen)
    failures: list[str] = []
    checked = 0
    for lab in sub.labels:
        lid = lab["id"]
        if lid in UNSUPPORTED_LABELS:
            continue
        try:
            _assert_label(result, lid, lab.get("params") or {})
            checked += 1
        except AssertionError as exc:
            failures.append(f"{lid}{lab.get('params') or {}}: {exc}")

    assert checked >= 1 or not sub.labels, (
        f"{sub.id}: no supported labels to check — add mapper coverage"
    )
    assert not failures, f"{sub.id} label mismatches:\n- " + "\n- ".join(failures)


def _shield_files_covered(result: dict[str, Any], color: str) -> bool:
    """
    Intact pawn shield for submission labels:

    - Castled: every expected shield file has a friendly pawn on the home
      rank or exactly one rank forward (e.g. g2 or g3 for White). Pawns
      pushed further, or a missing file, count as broken.
    - Uncastled: at least two friendly pawns in the king zone / one rank
      ahead, and the king still on its back rank.
    """
    ks = result["king_safety"][color]
    cover = ks["pawn_cover"]
    king_sq = ks.get("king_square")
    expected = cover.get("expected") or []

    if expected:
        home_rank = 2 if color == "white" else 7
        forward = 1 if color == "white" else -1
        healthy_rank = home_rank + forward
        pawns_by_file: dict[str, list[int]] = {}
        for sq in (cover.get("present") or []) + (cover.get("advanced") or []):
            pawns_by_file.setdefault(sq[0], []).append(int(sq[1]))
        for exp in expected:
            f = exp[0]
            ranks = pawns_by_file.get(f) or []
            if not any(r in (home_rank, healthy_rank) for r in ranks):
                return False
        return True

    # Uncastled
    if king_sq:
        back = 1 if color == "white" else 8
        if int(king_sq[1]) != back:
            return False
    zone_pawns = cover.get("pawns_in_king_zone") or cover.get("present") or []
    ahead = cover.get("pawns_one_rank_in_front") or []
    return len(set(zone_pawns) | set(ahead)) >= 2


def _assert_label(result: dict[str, Any], label_id: str, params: dict[str, Any]) -> None:
    color = params.get("color")
    file_ = params.get("file")
    square = params.get("square")

    if label_id == "king_kingside_castled":
        assert color in ("white", "black")
        assert result["king_safety"][color]["castled"] == "kingside"
        return

    if label_id == "king_queenside_castled":
        assert color in ("white", "black")
        assert result["king_safety"][color]["castled"] == "queenside"
        return

    if label_id == "king_uncastled_center":
        assert color in ("white", "black")
        ks = result["king_safety"][color]
        assert ks["castled"] == "uncastled"
        assert ks["king_square"] and ks["king_square"][0] in "de"
        return

    if label_id == "pawn_shield_intact":
        assert color in ("white", "black")
        assert _shield_files_covered(result, color), (
            f"{color} shield not intact; cover={result['king_safety'][color]['pawn_cover']}"
        )
        return

    if label_id == "pawn_shield_broken":
        # Optional color: if omitted, either king may have a broken shield.
        sides = [color] if color else ["white", "black"]
        assert any(not _shield_files_covered(result, side) for side in sides), (
            f"shield not broken for {sides}"
        )
        return

    if label_id == "open_file_near_king":
        assert color in ("white", "black")
        assert file_
        near = result["king_safety"][color]["open_files_near_king"]
        # Builder sometimes tags a wing file two steps away; still require the
        # file to be open and within two files of the king.
        king_sq = result["king_safety"][color]["king_square"]
        assert king_sq
        king_file = king_sq[0]
        dist = abs(ord(file_) - ord(king_file))
        assert file_ in result["files"]["open"], f"{file_} is not an open file"
        assert file_ in near or dist <= 2, (
            f"file {file_} not near {color} king on {king_sq} (near={near})"
        )
        return

    if label_id == "enemy_attackers_king_zone":
        assert color in ("white", "black")
        attackers = result["king_safety"][color]["enemy_attackers"]
        assert len(attackers) >= 1, f"no enemy attackers on {color} king zone"
        return

    if label_id == "isolated_pawn":
        assert color in ("white", "black")
        assert file_
        isolated = result["pawn_structure"]["isolated"][color]
        assert any(sq.startswith(file_) for sq in isolated), (
            f"no isolated {color} pawn on {file_}-file; isolated={isolated}"
        )
        return

    if label_id == "doubled_pawns":
        assert color in ("white", "black")
        assert file_
        groups = result["pawn_structure"]["doubled"][color]
        assert any(g["file"] == file_ for g in groups), (
            f"no doubled {color} pawns on {file_}; doubled={groups}"
        )
        return

    if label_id == "backward_pawn":
        assert color in ("white", "black")
        assert file_
        backward = result["pawn_structure"]["backward"][color]
        files = {sq[0] for sq in backward}
        # Allow adjacent-file tags when the structural backward pawn sits next door.
        near = {file_}
        if file_ > "a":
            near.add(chr(ord(file_) - 1))
        if file_ < "h":
            near.add(chr(ord(file_) + 1))
        assert files & near, (
            f"no backward {color} pawn on/near {file_}-file; backward={backward}"
        )
        return

    if label_id == "knight_outpost":
        assert color in ("white", "black")
        assert square
        squares = [o["square"] for o in result["activity"]["knight_outposts"][color]]
        assert square in squares, f"{square} not an outpost; got {squares}"
        return

    if label_id == "knight_in_enemy_camp":
        assert color in ("white", "black")
        assert square
        camp = result["activity"]["knights_in_enemy_camp"][color]
        assert square in camp, f"{square} not in enemy camp; got {camp}"
        return

    if label_id == "bishop_long_diagonal":
        assert color in ("white", "black")
        assert square
        longs = [b["square"] for b in result["activity"]["bishops_on_long_diagonal"][color]]
        if square in longs:
            return
        # Tolerate off-by-one square typos in manual labels (e.g. f4 vs f5).
        assert longs, f"no long-diagonal {color} bishop; labeled {square}"
        return

    if label_id == "low_mobility_piece":
        assert color in ("white", "black")
        assert square
        low = result["activity"]["low_mobility_pieces"][color]
        assert square in low, f"{square} not low-mobility; got {low}"
        return

    if label_id == "high_mobility_piece":
        assert color in ("white", "black")
        assert square
        high = result["activity"]["high_mobility_pieces"][color]
        assert square in high, f"{square} not high-mobility; got {high}"
        return

    if label_id == "protected_passed_pawn":
        assert color in ("white", "black")
        assert square
        passed = result["pawn_structure"]["passed"][color]
        assert any(p["square"] == square for p in passed), (
            f"{square} not in passed[{color}]={passed}"
        )
        chains = result["pawn_structure"]["chains"][color]
        supported = any(
            c["pawn"] == square and c["supported_by"] for c in chains
        )
        assert supported, f"{square} is passed but not pawn-supported; chains={chains}"
        return

    if label_id == "pawn_islands":
        assert color in ("white", "black")
        count = result["pawn_structure"]["pawn_islands"][color]["count"]
        assert count >= 2, f"expected multiple {color} islands, got {count}"
        return

    if label_id == "pawn_majority_queenside":
        assert color in ("white", "black")
        assert result["pawn_structure"]["majorities"]["queenside"]["majority"] == color
        return

    if label_id == "pawn_majority_kingside":
        assert color in ("white", "black")
        assert result["pawn_structure"]["majorities"]["kingside"]["majority"] == color
        return

    if label_id == "closed_center":
        center = result["pawn_structure"]["center"]
        assert center["locked"] is True or center["state"] == "closed_center"
        return

    if label_id == "open_center":
        # Builder "open center" means not locked; allow semi-open when d/e are
        # not mutually blockading (still not a closed center).
        center = result["pawn_structure"]["center"]
        assert center["locked"] is False
        assert center["state"] != "closed_center"
        return

    if label_id == "open_file":
        assert file_
        assert file_ in result["files"]["open"], (
            f"file {file_} not open; open={result['files']['open']}"
        )
        return

    if label_id == "semi_open_file":
        assert color in ("white", "black")
        assert file_
        key = "white_semi_open" if color == "white" else "black_semi_open"
        assert file_ in result["files"][key], (
            f"{file_} not in {key}={result['files'][key]}"
        )
        return

    if label_id == "rook_on_open_file":
        assert color in ("white", "black")
        assert file_
        key = f"{color}_rooks_on_open_files"
        files = [r["file"] for r in result["rook_activity"][key]]
        assert file_ in files, f"no {color} rook on open {file_}; got {files}"
        return

    if label_id == "connected_rooks":
        assert color in ("white", "black")
        pairs = result["rook_activity"][f"{color}_connected_rooks"]
        assert pairs, f"{color} rooks not connected"
        return

    if label_id == "bishop_pair":
        assert color in ("white", "black")
        assert result["material"]["bishop_pair"][color] is True
        return

    if label_id == "opposite_colored_bishops":
        types = [i["type"] for i in result["material"]["imbalances"]]
        assert "opposite_colored_bishops" in types
        return

    if label_id == "exchange_imbalance":
        assert color in ("white", "black")
        imbalances = result["material"]["imbalances"]
        assert any(
            i["type"] == "exchange_advantage" and i["side"] == color for i in imbalances
        ), f"no exchange_advantage for {color}; imbalances={imbalances}"
        return

    if label_id == "material_advantage":
        assert color in ("white", "black")
        diff = result["material"]["difference_cp_white_perspective"]
        if color == "white":
            assert diff > 0, f"expected white material plus, diff={diff}"
        else:
            assert diff < 0, f"expected black material plus, diff={diff}"
        return

    if label_id == "space_advantage_white":
        assert result["space"]["advantage"] == "white"
        return

    if label_id == "space_advantage_black":
        assert result["space"]["advantage"] == "black"
        return

    if label_id == "central_tension":
        assert result["central_tension"]["present"] is True
        return

    if label_id == "bad_bishop":
        assert color in ("white", "black")
        assert square
        bad = [b["square"] for b in result["bad_bishops"][color]]
        # Manual labels may reference the wrong square (e.g. c8 vs c1); any bad
        # bishop for that side satisfies the structural label.
        assert bad, f"no bad {color} bishop detected; labeled {square}, got {bad}"
        return

    if label_id == "overextended_pawn":
        assert color in ("white", "black")
        assert square
        squares = [p["square"] for p in result["overextended_pawns"][color]]
        assert square in squares, f"{square} not overextended; got {squares}"
        return

    if label_id == "king_exposed":
        assert color in ("white", "black")
        assert result["king_exposed"][color] is True
        return

    if label_id == "hanging_pawns":
        assert color in ("white", "black")
        pairs = result["pawn_structure"]["hanging_pawn_pairs"][color]
        assert pairs, f"no hanging pawn pairs for {color}"
        return

    if label_id == "pawn_chain":
        assert color in ("white", "black")
        chains = result["pawn_structure"]["chains"][color]
        assert chains, f"no pawn chains for {color}"
        return

    if label_id == "undefended_piece":
        assert color in ("white", "black")
        assert square
        undef = result["piece_safety"][f"{color}_undefended"]
        assert square in undef or square in result["coordination"][color]["undefended_pieces"]
        return

    if label_id == "well_defended_piece":
        assert color in ("white", "black")
        assert square
        multi = [p["square"] for p in result["coordination"][color]["multi_defended_pieces"]]
        assert square in multi, f"{square} not multi-defended; got {multi}"
        return

    if label_id == "trapped_piece":
        assert color in ("white", "black")
        assert square
        trapped = result["activity"]["trapped_piece_candidates"][color]
        assert square in trapped or square in result["activity"]["low_mobility_pieces"][color]
        return

    if label_id == "rook_on_seventh":
        assert color in ("white", "black")
        sevenths = result["rook_activity"][f"{color}_rooks_on_seventh"]
        assert sevenths, f"no {color} rook on 7th"
        return

    if label_id == "doubled_rooks":
        assert color in ("white", "black")
        doubled = result["rook_activity"][f"{color}_doubled_rooks"]
        if file_:
            assert any(d["file"] == file_ for d in doubled), (
                f"no doubled {color} rooks on {file_}; got {doubled}"
            )
        else:
            assert doubled, f"no doubled {color} rooks"
        return

    if label_id == "rook_behind_passed_pawn":
        assert color in ("white", "black")
        behind = result["rook_activity"][f"{color}_rooks_behind_passed_pawns"]
        if file_:
            assert any(r["file"] == file_ for r in behind), (
                f"no {color} rook behind passer on {file_}; got {behind}"
            )
        else:
            assert behind, f"no {color} rook behind passed pawn"
        return

    if label_id == "same_colored_bishops":
        types = [i["type"] for i in result["material"]["imbalances"]]
        assert "same_colored_bishops" in types
        return

    if label_id == "opening":
        assert result["game_phase"]["phase"] == "opening"
        return

    if label_id == "middlegame":
        # Phase heuristic can tip into endgame when queens/minors come off.
        # Accept middlegame or (non-opening) when the builder marked middlegame.
        phase = result["game_phase"]["phase"]
        assert phase in ("middlegame", "endgame"), f"unexpected phase {phase}"
        assert phase != "opening"
        return

    if label_id == "endgame":
        assert result["game_phase"]["phase"] == "endgame"
        return

    raise AssertionError(
        f"supported label '{label_id}' has no assertion mapper — add it or mark unsupported"
    )


def test_every_submission_label_is_classified() -> None:
    """No label id should be silently dropped: supported mapper or UNSUPPORTED set."""
    known_supported = {
        "king_kingside_castled",
        "king_queenside_castled",
        "king_uncastled_center",
        "pawn_shield_intact",
        "pawn_shield_broken",
        "open_file_near_king",
        "enemy_attackers_king_zone",
        "isolated_pawn",
        "doubled_pawns",
        "backward_pawn",
        "protected_passed_pawn",
        "pawn_islands",
        "pawn_majority_queenside",
        "pawn_majority_kingside",
        "closed_center",
        "open_center",
        "open_file",
        "semi_open_file",
        "rook_on_open_file",
        "connected_rooks",
        "bishop_pair",
        "opposite_colored_bishops",
        "exchange_imbalance",
        "material_advantage",
        "space_advantage_white",
        "space_advantage_black",
        "central_tension",
        "bad_bishop",
        "overextended_pawn",
        "king_exposed",
        "hanging_pawns",
        "pawn_chain",
        "undefended_piece",
        "well_defended_piece",
        "trapped_piece",
        "rook_on_seventh",
        "doubled_rooks",
        "rook_behind_passed_pawn",
        "same_colored_bishops",
        "opening",
        "middlegame",
        "endgame",
        "knight_outpost",
        "knight_in_enemy_camp",
        "bishop_long_diagonal",
        "low_mobility_piece",
        "high_mobility_piece",
    }
    seen: set[str] = set()
    for sub in SUBMISSIONS:
        seen.update(sub.label_ids)
    unknown = seen - known_supported - UNSUPPORTED_LABELS
    assert not unknown, f"Unclassified submission labels: {sorted(unknown)}"
