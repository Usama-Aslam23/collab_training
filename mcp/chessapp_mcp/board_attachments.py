"""Build structured board payloads from MCP tool results for the chat UI."""

from __future__ import annotations

import json
from typing import Any

_START_FEN = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"


def _parse_result(raw: str) -> dict[str, Any] | list[Any] | None:
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return None
    if isinstance(data, dict) and data.get("error"):
        return None
    return data


def _orientation_for_user(white: str, black: str, username: str | None) -> str:
    if not username:
        return "white"
    u = username.lower()
    if black.lower() == u:
        return "black"
    if white.lower() == u:
        return "white"
    return "white"


def _game_title(data: dict[str, Any]) -> str:
    w = data.get("white_player") or "White"
    b = data.get("black_player") or "Black"
    opening = data.get("opening_name")
    base = f"{w} vs {b}"
    if opening:
        return f"{base} — {opening}"
    return base


def _slim_positions(positions: list[dict[str, Any]], *, limit: int = 200) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for p in positions[:limit]:
        ply = p.get("ply_number")
        fen = p.get("fen")
        if ply is None or not fen:
            continue
        row: dict[str, Any] = {
            "ply": int(ply),
            "fen": str(fen),
        }
        if p.get("move_san"):
            row["san"] = p["move_san"]
        if p.get("tag_type"):
            row["tag"] = p["tag_type"]
        if p.get("best_move_uci"):
            row["best_uci"] = p["best_move_uci"]
        if p.get("move_uci"):
            row["played_uci"] = p["move_uci"]
        out.append(row)
    return out


def _critical_plies_from_summary(summary: dict[str, Any]) -> list[int]:
    plies: list[int] = []
    mistakes = summary.get("mistakes") or []
    if isinstance(mistakes, list):
        for m in mistakes:
            if isinstance(m, dict) and m.get("ply") is not None:
                plies.append(int(m["ply"]))
    return sorted(set(plies))


def _board_from_imported_game(
    data: dict[str, Any],
    *,
    provider_username: str | None = None,
) -> dict[str, Any]:
    w = str(data.get("white_player") or "White")
    b = str(data.get("black_player") or "Black")
    return {
        "mode": "game",
        "game_id": int(data["id"]),
        "title": _game_title(data),
        "orientation": _orientation_for_user(w, b, provider_username),
        "pgn": data.get("raw_pgn"),
        "opening_name": data.get("opening_name"),
        "result": data.get("result"),
    }


def _board_from_analysis(
    data: dict[str, Any],
    *,
    game_id: int | None,
    provider_username: str | None = None,
) -> dict[str, Any] | None:
    detail = data.get("detail")
    summary = data.get("summary")
    if isinstance(detail, dict):
        gid = int(detail.get("id") or game_id or 0)
        if not gid:
            return None
        positions = detail.get("positions") or []
        board = {
            "mode": "game",
            "game_id": gid,
            "title": _game_title(detail),
            "orientation": _orientation_for_user(
                str(detail.get("white_player") or "White"),
                str(detail.get("black_player") or "Black"),
                provider_username,
            ),
            "opening_name": detail.get("opening_name"),
            "result": detail.get("result"),
        }
        if isinstance(positions, list) and positions:
            board["positions"] = _slim_positions(positions)
            board["critical_plies"] = sorted(
                {
                    int(p["ply"])
                    for p in board["positions"]
                    if p.get("tag") in ("blunder", "mistake", "inaccuracy")
                }
            )
        return board
    if isinstance(summary, dict) and game_id:
        return {
            "mode": "game",
            "game_id": int(game_id),
            "title": _game_title(summary) if summary.get("white_player") else f"Game #{game_id}",
            "critical_plies": _critical_plies_from_summary(summary),
        }
    return None


def _board_from_line(data: dict[str, Any], *, interactive: bool = True) -> dict[str, Any]:
    side = (data.get("course_side") or data.get("side") or "white").lower()
    return {
        "mode": "line",
        "line_id": str(data["id"]),
        "title": f"{data.get('course_title', 'Course')} — {data.get('name', 'Line')}",
        "starting_fen": data.get("starting_fen") or _START_FEN,
        "moves_san": list(data.get("moves_san") or []),
        "side": "black" if side == "black" else "white",
        "interactive": interactive,
    }


def _board_from_parsed_position(data: dict[str, Any]) -> dict[str, Any] | None:
    att = data.get("board_attachment")
    if isinstance(att, dict) and att.get("mode") == "line":
        return att
    moves = data.get("moves_applied_san") or []
    fen = data.get("fen")
    if not fen or not moves:
        return None
    return {
        "mode": "line",
        "line_id": "coach-parsed-position",
        "title": "Coach position",
        "starting_fen": "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1",
        "moves_san": list(moves),
        "side": data.get("side_to_move") or "white",
        "interactive": True,
        "played_count": len(moves),
    }


def _board_from_theory_position(data: dict[str, Any]) -> dict[str, Any] | None:
    pos = data.get("position")
    if not isinstance(pos, dict) or not pos.get("ok"):
        return None
    moves = pos.get("moves_applied_san") or []
    if not moves:
        return None
    return {
        "mode": "line",
        "line_id": "coach-parsed-position",
        "title": "Theory position",
        "starting_fen": "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1",
        "moves_san": list(moves),
        "side": pos.get("side_to_move") or "white",
        "interactive": True,
        "played_count": len(moves),
    }


def _board_from_opening_state(
    data: dict[str, Any],
    args: dict[str, Any],
) -> dict[str, Any] | None:
    fen = data.get("fen")
    if not fen:
        return None
    line_id = args.get("line_id")
    if not line_id:
        return None
    played = list(args.get("played_san") or [])
    return {
        "mode": "line",
        "line_id": str(line_id),
        "title": "Opening position",
        "starting_fen": fen,
        "moves_san": played,
        "side": "white",
        "interactive": True,
        "played_count": len(played),
    }


def _board_from_games_list(data: dict[str, Any], provider_username: str | None) -> dict[str, Any] | None:
    games = data.get("games")
    if not isinstance(games, list) or not games:
        return None
    g = games[0]
    if not isinstance(g, dict) or g.get("id") is None:
        return None
    w = str(g.get("white") or g.get("white_player") or "White")
    b = str(g.get("black") or g.get("black_player") or "Black")
    return {
        "mode": "game",
        "game_id": int(g["id"]),
        "title": _game_title(
            {
                "white_player": w,
                "black_player": b,
                "opening_name": g.get("opening") or g.get("opening_name"),
            }
        ),
        "orientation": _orientation_for_user(w, b, provider_username),
        "opening_name": g.get("opening") or g.get("opening_name"),
        "result": g.get("result"),
    }


def extract_board_attachments(
    tool_runs: list[tuple[str, dict[str, Any], str]],
    *,
    provider_username: str | None = None,
) -> list[dict[str, Any]]:
    """
    tool_runs: (tool_name, arguments, raw_json_result)
    Returns deduplicated board attachment dicts (latest wins per game_id/line_id).
    """
    by_key: dict[str, dict[str, Any]] = {}

    for name, args, raw in tool_runs:
        data = _parse_result(raw)
        if data is None:
            continue

        board: dict[str, Any] | None = None

        if name == "trainer_get_imported_game" and isinstance(data, dict):
            board = _board_from_imported_game(data, provider_username=provider_username)
        elif name == "trainer_get_game_analysis":
            gid = args.get("game_id")
            if isinstance(data, dict):
                board = _board_from_analysis(
                    data,
                    game_id=int(gid) if gid is not None else None,
                    provider_username=provider_username,
                )
        elif name == "trainer_fetch_latest_game" and isinstance(data, dict):
            game = data.get("game")
            if isinstance(game, dict) and game.get("id") is not None:
                board = _board_from_imported_game(
                    {
                        "id": game["id"],
                        "white_player": game.get("white_player") or game.get("white"),
                        "black_player": game.get("black_player") or game.get("black"),
                        "opening_name": game.get("opening_name") or game.get("opening"),
                        "result": game.get("result"),
                        "raw_pgn": game.get("raw_pgn"),
                    },
                    provider_username=provider_username,
                )
                analysis = data.get("analysis")
                if isinstance(analysis, dict) and isinstance(analysis.get("insights"), dict):
                    mistakes = analysis.get("mistakes") or []
                    board["critical_plies"] = sorted(
                        {
                            int(m["move_number"])
                            for m in mistakes
                            if isinstance(m, dict) and m.get("move_number") is not None
                        }
                    )
        elif name in ("trainer_fetch_games", "trainer_sync_and_fetch_games", "trainer_list_imported_games"):
            if isinstance(data, dict):
                board = _board_from_games_list(data, provider_username)
            elif isinstance(data, list) and data and isinstance(data[0], dict):
                board = _board_from_games_list({"games": data}, provider_username)
        elif name == "trainer_get_line" and isinstance(data, dict):
            board = _board_from_line(data)
        elif name == "trainer_opening_state" and isinstance(data, dict):
            board = _board_from_opening_state(data, args)
        elif name == "parse_line_position" and isinstance(data, dict):
            board = _board_from_parsed_position(data)
        elif name == "search_opening_theory" and isinstance(data, dict):
            board = _board_from_theory_position(data)
        elif name == "analyzer_get_game" and isinstance(data, dict):
            board = _board_from_analysis(
                {"detail": data},
                game_id=int(data.get("id") or 0) or None,
                provider_username=provider_username,
            )

        if not board:
            continue

        key = f"{board['mode']}:{board.get('game_id') or board.get('line_id')}"
        prev = by_key.get(key)
        if prev:
            # Merge richer fields
            for field in ("pgn", "positions", "critical_plies", "moves_san", "starting_fen"):
                if board.get(field) and not prev.get(field):
                    prev[field] = board[field]
            by_key[key] = prev
        else:
            by_key[key] = board

    # Omit full PGN from chat payloads — the UI loads it by game_id.
    for board in by_key.values():
        if board.get("mode") == "game" and "pgn" in board:
            board.pop("pgn", None)

    return list(by_key.values())
