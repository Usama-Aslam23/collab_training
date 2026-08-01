import hashlib
import io
from datetime import datetime, timezone
from typing import Any

import chess.pgn
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from chessapp.shared.config import settings as platform_settings

from chessapp.analysis.models.game import Game
from chessapp.analysis.models.game_position import GamePosition
from chessapp.analysis.models.position import Position
from chessapp.games.services.pgn_metadata import opening_name_from_pgn_headers as _opening_name_from_pgn_headers


def _normalize_fen(fen: str) -> str:
    """Normalize FEN to canonical form: piece placement, side, castling, en passant (no halfmove/fullmove)."""
    parts = fen.split()
    return " ".join(parts[:4]) if len(parts) >= 4 else fen


def _fen_position_hash(fen_key: str) -> str:
    """Return SHA-256 hex digest of fen_key for position_hash column."""
    return hashlib.sha256(fen_key.encode()).hexdigest()


def _parse_played_at(date_str: str | None) -> datetime | None:
    """Parse PGN Date header (e.g. 2024.01.15) to timezone-aware datetime."""
    if not date_str or "?" in date_str:
        return None
    try:
        # PGN date format: YYYY.MM.DD
        dt = datetime.strptime(date_str.strip()[:10], "%Y.%m.%d")
        return dt.replace(tzinfo=timezone.utc)
    except (ValueError, TypeError):
        return None


def _game_metadata_from_headers(headers: Any) -> dict[str, Any]:
    """Build Game row kwargs from PGN headers."""
    white_elo = headers.get("WhiteElo") or headers.get("White Elo")
    black_elo = headers.get("BlackElo") or headers.get("Black Elo")
    try:
        we = int(white_elo) if white_elo and str(white_elo).strip().isdigit() else None
    except (ValueError, TypeError):
        we = None
    try:
        be = int(black_elo) if black_elo and str(black_elo).strip().isdigit() else None
    except (ValueError, TypeError):
        be = None

    return {
        "white_player": (headers.get("White") or "?").strip()[:255],
        "black_player": (headers.get("Black") or "?").strip()[:255],
        "white_elo": we,
        "black_elo": be,
        "result": (headers.get("Result") or "*").strip()[:20],
        "time_control": (headers.get("TimeControl") or "").strip()[:50] or None,
        "played_at": _parse_played_at(headers.get("Date")),
        "opening_name": _opening_name_from_pgn_headers(headers),
        "termination": (headers.get("Termination") or "").strip()[:255] or None,
    }


def _get_or_create_position(
    session: Session,
    fen_key: str,
    fen_full: str | None,
    position_hash: str,
) -> tuple[Position, bool]:
    """Return (position, created). Safe under parallel imports (shared starting FENs)."""
    existing = session.execute(select(Position).where(Position.fen_key == fen_key)).scalars().first()
    if existing:
        return existing, False

    if platform_settings().database_url.startswith("postgresql"):
        from sqlalchemy.dialects.postgresql import insert as pg_insert

        inserted_id = session.execute(
            pg_insert(Position)
            .values(fen_key=fen_key, fen_full=fen_full, position_hash=position_hash)
            .on_conflict_do_nothing(index_elements=["fen_key"])
            .returning(Position.id)
        ).scalar_one_or_none()
        if inserted_id is not None:
            row = session.get(Position, int(inserted_id))
            if row is None:
                raise RuntimeError("position insert returned id but row missing")
            return row, True
        row = session.execute(select(Position).where(Position.fen_key == fen_key)).scalars().first()
        if row is None:
            raise RuntimeError(f"position missing after upsert for fen_key={fen_key[:40]!r}")
        return row, False

    position = Position(fen_key=fen_key, fen_full=fen_full, position_hash=position_hash)
    session.add(position)
    try:
        session.flush()
        return position, True
    except IntegrityError:
        session.rollback()
        row = session.execute(select(Position).where(Position.fen_key == fen_key)).scalars().first()
        if row is None:
            raise
        return row, False


def _side_to_move_str(turn: bool) -> str:
    """Return 'white' or 'black' from chess.Board.turn."""
    return "white" if turn else "black"


def ingest_pgn(
    session: Session,
    user_id: int,
    raw_pgn: str,
    source: str,
    source_game_id: str | None = None,
    *,
    opening_name: str | None = None,
) -> dict[str, int]:
    """
    Parse PGN, create one Game row, deduplicate positions by fen_key,
    insert new positions and game_positions for each ply. Return stats.
    """
    handle = io.StringIO(raw_pgn.strip())
    game_node = chess.pgn.read_game(handle)
    if game_node is None:
        raise ValueError("No game found in PGN")

    metadata = _game_metadata_from_headers(game_node.headers)
    if opening_name and not metadata.get("opening_name"):
        metadata["opening_name"] = opening_name.strip()[:255] or None
    game = Game(
        user_id=user_id,
        source=source[:50],
        source_game_id=source_game_id[:255] if source_game_id else None,
        raw_pgn=raw_pgn,
        **metadata,
    )
    session.add(game)
    session.flush()

    positions_created = 0
    game_positions_created = 0
    board = game_node.board()
    ply = 0

    # Ply 0: initial position
    fen_full = board.fen()
    fen_key = _normalize_fen(fen_full)
    pos_hash = _fen_position_hash(fen_key)
    position, created = _get_or_create_position(session, fen_key, fen_full, pos_hash)
    if created:
        positions_created += 1
    gp = GamePosition(
        game_id=game.id,
        position_id=position.id,
        ply_number=ply,
        move_uci=None,
        move_san=None,
        side_to_move=_side_to_move_str(board.turn),
    )
    session.add(gp)
    game_positions_created += 1
    ply += 1

    # Remaining plies: after each move
    for move in game_node.mainline_moves():
        move_uci = move.uci()
        move_san = board.san(move)
        board.push(move)
        fen_full = board.fen()
        fen_key = _normalize_fen(fen_full)
        pos_hash = _fen_position_hash(fen_key)
        position, created = _get_or_create_position(session, fen_key, fen_full, pos_hash)
        if created:
            positions_created += 1
        gp = GamePosition(
            game_id=game.id,
            position_id=position.id,
            ply_number=ply,
            move_uci=move_uci[:20] if move_uci else None,
            move_san=move_san[:50] if move_san else None,
            side_to_move=_side_to_move_str(board.turn),
        )
        session.add(gp)
        game_positions_created += 1
        ply += 1

    return {
        "game_id": game.id,
        "positions_created": positions_created,
        "game_positions_created": game_positions_created,
    }
