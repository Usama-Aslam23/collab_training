"""Pluggable opening data sources."""

from __future__ import annotations

from typing import Any, Protocol

import chess


class OpeningDataSource(Protocol):
    """Fetch raw opening statistics for a position. Implementations stay HTTP/DB-specific."""

    name: str

    async def fetch_raw(
        self,
        *,
        board: chess.Board,
        fen_for_request: str,
        play_uci: str,
    ) -> dict[str, Any] | None:
        """
        Return a provider-specific dict suitable for normalize_*(), or None on soft failure.

        fen_for_request + play_uci are how this source queries (e.g. Lichess query string).
        """
        ...
