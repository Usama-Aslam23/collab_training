"""Tests for analysis detail user enrichment."""

from __future__ import annotations

import uuid

from chessapp.games.models import ImportedGame, PlatformAccount
from chessapp.games.services.analysis_detail import (
    enrich_analysis_detail_for_user,
    played_by_from_position,
    user_outcome_from_result,
)


def test_user_outcome_black_win_on_0_1() -> None:
    assert user_outcome_from_result("0-1", "black") == "win"
    assert user_outcome_from_result("0-1", "white") == "loss"


def test_played_by_opposite_of_side_to_move() -> None:
    assert played_by_from_position({"side_to_move": "white"}) == "black"
    assert played_by_from_position({"side_to_move": "black"}) == "white"


def test_enrich_analysis_detail() -> None:
    from chessapp.shared.database import SessionLocal
    from chessapp.shared.users import resolve_user_id

    cid = f"enr-{uuid.uuid4().hex[:8]}"
    db = SessionLocal()
    try:
        uid = resolve_user_id(db, cid)
        acc = PlatformAccount(
            client_id=cid,
            provider="lichess",
            provider_username="enrhero",
        )
        db.add(acc)
        db.flush()
        g = ImportedGame(
            client_id=cid,
            user_id=uid,
            platform_account_id=acc.id,
            source="lichess",
            source_game_id=f"g-{uuid.uuid4().hex[:8]}",
            raw_pgn="",
            white_player="other",
            black_player="enrhero",
            result="0-1",
            time_class="rapid",
            analysis_complete=True,
        )
        db.add(g)
        db.flush()
        out = enrich_analysis_detail_for_user({"result": "0-1", "positions": []}, g, db)
        assert out["user_color"] == "black"
        assert out["user_outcome"] == "win"
        assert "won" in out["user_result_label"].lower()
        assert out["time_class"] == "rapid"
    finally:
        db.close()
