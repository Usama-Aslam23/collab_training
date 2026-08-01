"""Resolve which color the linked platform account played in an imported game."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from chessapp.games.models import ImportedGame, PlatformAccount


def resolve_user_color(session: Session, game: ImportedGame) -> str:
    """Return 'white', 'black', or 'unknown' from platform account vs PGN player names."""
    usernames: list[str] = []
    if game.platform_account_id:
        acc = session.get(PlatformAccount, int(game.platform_account_id))
        if acc and acc.provider_username:
            usernames.append(acc.provider_username.strip().lower())
    if not usernames:
        rows = session.execute(
            select(PlatformAccount.provider_username).where(
                PlatformAccount.client_id == game.client_id,
                PlatformAccount.is_active.is_(True),
            )
        ).scalars().all()
        usernames = [str(u).strip().lower() for u in rows if u]

    if not usernames:
        return "unknown"

    white = (game.white_player or "").strip().lower()
    black = (game.black_player or "").strip().lower()
    for u in usernames:
        if not u:
            continue
        if u == white:
            return "white"
        if u == black:
            return "black"
    return "unknown"
