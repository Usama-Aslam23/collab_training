import hashlib
import io
from datetime import datetime, timezone
from typing import Any

import chess.pgn
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.game import Game
from app.models.game_position import GamePosition
from app.models.position import Position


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
        "opening_name": (headers.get("Opening") or "").strip()[:255] or None,
        "termination": (headers.get("Termination") or "").strip()[:255] or None,
    }


def _get_or_create_position(
    session: Session,
    fen_key: str,
    fen_full: str | None,
    position_hash: str,
) -> tuple[Position, bool]:
    """Return (position, created). Creates position only if it does not exist."""
    position = session.execute(select(Position).where(Position.fen_key == fen_key)).scalars().first()
    if position:
        return position, False
    position = Position(
        fen_key=fen_key,
        fen_full=fen_full,
        position_hash=position_hash,
    )
    session.add(position)
    session.flush()
    return position, True


def _side_to_move_str(turn: bool) -> str:
    """Return 'white' or 'black' from chess.Board.turn."""
    return "white" if turn else "black"


def ingest_pgn(
    session: Session,
    user_id: int,
    raw_pgn: str,
    source: str,
    source_game_id: str | None = None,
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
