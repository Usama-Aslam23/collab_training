"""Persist and load game insight snapshots (dual-write during migration)."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from chessapp.games.models import ImportedGame
from chessapp.insights.intelligence_snapshot import (
    build_snapshot,
    extract_index_fields,
    snapshot_from_json,
    snapshot_to_json,
)
from chessapp.insights.snapshot_user import resolve_user_color
from chessapp.insights.models.game_insight_snapshot import GameInsightSnapshot
from chessapp.shared.users import resolve_user_id


def load_snapshot(db: Session, game: ImportedGame) -> dict | None:
    """Prefer normalized table; fall back to legacy column on imported_games."""
    row = db.execute(
        select(GameInsightSnapshot).where(GameInsightSnapshot.imported_game_id == game.id)
    ).scalar_one_or_none()
    if row is not None:
        return snapshot_from_json(row.snapshot_json)
    return snapshot_from_json(game.intelligence_snapshot)


def persist_game_snapshot(
    session: Session,
    game: ImportedGame,
    detail: dict,
) -> dict | None:
    """
    Build snapshot from analysis detail and store on imported_games + game_insight_snapshots.
    Returns None when analysis is not complete enough for a snapshot.
    """
    if not detail.get("insights") and not (detail.get("positions") or []):
        return None

    user_color = resolve_user_color(session, game)
    snap = build_snapshot(game, detail, user_color=user_color)
    raw = snapshot_to_json(snap)
    game.intelligence_snapshot = raw

    if game.user_id is None:
        game.user_id = resolve_user_id(session, game.client_id)

    row = session.execute(
        select(GameInsightSnapshot).where(GameInsightSnapshot.imported_game_id == game.id)
    ).scalar_one_or_none()
    if row is None:
        row = GameInsightSnapshot(
            imported_game_id=game.id,
            user_id=int(game.user_id),
            analysis_run_id=game.analysis_run_id,
            snapshot_json=raw,
        )
        session.add(row)
    else:
        row.snapshot_json = raw
        row.user_id = int(game.user_id)
        row.analysis_run_id = game.analysis_run_id

    index_fields = extract_index_fields(snap, game)
    row.snapshot_version = index_fields["snapshot_version"]
    row.catalog_uci = index_fields["catalog_uci"]
    row.opening_family = index_fields["opening_family"]
    row.eco = index_fields["eco"]
    row.user_color = index_fields["user_color"]
    row.opening_standing = index_fields["opening_standing"]
    row.user_accuracy = index_fields["user_accuracy"]
    row.played_at = index_fields["played_at"]
    row.time_class = index_fields["time_class"]
    row.source = index_fields["source"]

    session.flush()
    return snap
