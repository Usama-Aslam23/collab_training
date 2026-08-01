"""Minimal opening enrichment for insights (pre-move FEN, stop at book exit)."""

from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock, MagicMock

from chessapp.analysis.schemas.opening import OpeningInfo, OpeningMoveInfo, OpeningNameInfo
from chessapp.analysis.services.opening.service import OpeningService


def _info(*, moves: list[OpeningMoveInfo], is_book: bool = True) -> OpeningInfo:
    return OpeningInfo(
        opening=OpeningNameInfo(name="Italian Game", eco="C50"),
        moves=moves,
        is_book=is_book,
    )


def test_enrich_opening_for_insights_stops_after_book_exit():
    session = MagicMock()
    svc = OpeningService(session)

    book_move = OpeningMoveInfo(uci="e2e4", san="e4", popularity=0.2, winrate=0.5)
    off_book = OpeningMoveInfo(uci="g1f3", san="Nf3", popularity=0.2, winrate=0.5)

    async def fake_get(fen: str) -> OpeningInfo:
        if "4P3" in fen or fen.startswith("rnbqkbnr/pppppppp/8/8/4P3"):
            return _info(moves=[book_move])
        return _info(moves=[off_book], is_book=False)

    svc.get_opening_data = AsyncMock(side_effect=fake_get)  # type: ignore[method-assign]

    positions = [
        {"ply_number": 0, "fen": "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"},
        {
            "ply_number": 1,
            "fen": "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq - 0 1",
            "move_uci": "e2e4",
        },
        {
            "ply_number": 2,
            "fen": "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq - 0 1",
            "move_uci": "g8f6",
        },
    ]

    asyncio.run(svc.enrich_opening_for_insights(positions))

    assert positions[1].get("opening_data") is not None
    assert svc.get_opening_data.await_count >= 1
    # Should not fetch for every remaining ply after leaving book.
    assert svc.get_opening_data.await_count < 5
