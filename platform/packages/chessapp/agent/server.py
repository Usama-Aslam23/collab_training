"""
Chessapp MCP server — exposes platform API (:8000): games, analysis, insights, prep, coach.

Run: python -m chessapp.agent
"""

from __future__ import annotations

import json
import os
from typing import Any

from mcp.server.fastmcp import FastMCP

from .analysis_wait import format_analysis_summary, wait_for_game_analysis
from .client import AnalyzerClient, ApiError, TrainerClient
from .config import default_client_id
from .line_position import parse_line_position_json
from .move_verify import verify_opening_move_json
from .opening_theory import search_opening_theory_json
from .pawn_structure import analyze_pawn_structure_json, search_structure_theory_json
from .workflows import (
    fetch_games,
    fetch_latest_game,
    summarize_recent_openings,
    sync_and_fetch_games,
)

mcp = FastMCP(
    "chessapp",
    instructions=(
        "Chess study and game analysis. Pass client_id for per-user data (progress, synced games, "
        "intelligence). Read each tool description to match user intent — e.g. latest game from "
        "Chess.com requires a live platform pull, not cache-only reads."
    ),
)

trainer = TrainerClient()
analyzer = AnalyzerClient()


def _cid(client_id: str | None) -> str:
    cid = (client_id or default_client_id() or "").strip()
    if not cid:
        raise ValueError(
            "client_id is required (pass as argument or set DEFAULT_CLIENT_ID in MCP env)"
        )
    return cid


def _err(e: Exception) -> str:
    if isinstance(e, ApiError):
        return json.dumps({"error": True, "status": e.status, "detail": e.detail}, indent=2)
    return json.dumps({"error": True, "detail": str(e)}, indent=2)


def _summarize_analysis(detail: dict[str, Any]) -> dict[str, Any]:
    positions = detail.get("positions") or []
    mistakes = []
    for p in positions:
        tag = p.get("tag_type")
        if tag in ("blunder", "mistake", "inaccuracy"):
            mistakes.append(
                {
                    "ply": p.get("ply_number"),
                    "san": p.get("move_san"),
                    "tag": tag,
                    "cp_loss": p.get("cp_loss"),
                }
            )
    return {
        "id": detail.get("id"),
        "white_player": detail.get("white_player"),
        "black_player": detail.get("black_player"),
        "result": detail.get("result"),
        "opening_name": detail.get("opening_name"),
        "position_count": len(positions),
        "mistakes": mistakes[:30],
    }


# --- Health ---


@mcp.tool()
async def trainer_health() -> str:
    """Check Opening Trainer API is up (GET /health)."""
    try:
        return await trainer.call("GET", "/health", timeout=10.0)
    except Exception as e:
        return _err(e)


@mcp.tool()
async def analyzer_health() -> str:
    """Check Chessapp analyzer API is up (GET /)."""
    try:
        return await analyzer.call("GET", "/", timeout=10.0)
    except Exception as e:
        return _err(e)


# --- Courses & study ---


@mcp.tool()
async def trainer_list_courses() -> str:
    """List all published opening courses (GET /api/courses)."""
    try:
        return await trainer.call("GET", "/api/courses")
    except Exception as e:
        return _err(e)


@mcp.tool()
async def trainer_get_course(course_id: str) -> str:
    """Get course detail with line list (GET /api/courses/{course_id})."""
    try:
        return await trainer.call("GET", f"/api/courses/{course_id}")
    except Exception as e:
        return _err(e)


@mcp.tool()
async def trainer_get_line(line_id: str) -> str:
    """Get line detail: moves, steps, comments (GET /api/lines/{line_id})."""
    try:
        return await trainer.call("GET", f"/api/lines/{line_id}")
    except Exception as e:
        return _err(e)


@mcp.tool()
async def trainer_opening_state(
    line_id: str,
    played_san: list[str] | None = None,
    mode: str = "learn",
    start_at_index: int | None = None,
    max_plies: int | None = None,
) -> str:
    """Compute learn/review state for a line (POST /api/opening/state)."""
    try:
        body: dict[str, Any] = {
            "line_id": line_id,
            "played_san": played_san or [],
            "mode": mode,
        }
        if start_at_index is not None:
            body["start_at_index"] = start_at_index
        if max_plies is not None:
            body["max_plies"] = max_plies
        return await trainer.call("POST", "/api/opening/state", json_body=body)
    except Exception as e:
        return _err(e)


@mcp.tool()
async def trainer_try_move(
    fen: str,
    move_san: str | None = None,
    move_uci: str | None = None,
) -> str:
    """
    Check whether a move is legal on a FEN (POST /api/moves/try).
    fen: from parse_line_position or search_opening_theory position — not invented.
    """
    try:
        body: dict[str, Any] = {"fen": fen}
        if move_san:
            body["move_san"] = move_san
        if move_uci:
            body["move_uci"] = move_uci
        return await trainer.call("POST", "/api/moves/try", json_body=body)
    except Exception as e:
        return _err(e)


@mcp.tool()
async def trainer_get_progress(client_id: str | None = None) -> str:
    """List line progress for a study client (GET /api/progress)."""
    try:
        return await trainer.call("GET", "/api/progress", params=trainer.client_params(_cid(client_id)))
    except Exception as e:
        return _err(e)


@mcp.tool()
async def trainer_update_progress(
    line_id: str,
    client_id: str | None = None,
    completed: bool | None = None,
    failed: bool | None = None,
    step_index: int | None = None,
    step_correct: bool | None = None,
) -> str:
    """Record study progress (POST /api/progress)."""
    try:
        body: dict[str, Any] = {"client_id": _cid(client_id), "line_id": line_id}
        if completed is not None:
            body["completed"] = completed
        if failed is not None:
            body["failed"] = failed
        if step_index is not None:
            body["step_index"] = step_index
        if step_correct is not None:
            body["step_correct"] = step_correct
        return await trainer.call("POST", "/api/progress", json_body=body)
    except Exception as e:
        return _err(e)


@mcp.tool()
async def trainer_get_review_due(client_id: str | None = None) -> str:
    """Lines due for SRS review (GET /api/review/due)."""
    try:
        return await trainer.call("GET", "/api/review/due", params=trainer.client_params(_cid(client_id)))
    except Exception as e:
        return _err(e)


@mcp.tool()
async def trainer_get_weak_moves(client_id: str | None = None) -> str:
    """Weak move steps due for drill (GET /api/moves/weak)."""
    try:
        return await trainer.call("GET", "/api/moves/weak", params=trainer.client_params(_cid(client_id)))
    except Exception as e:
        return _err(e)


@mcp.tool()
async def trainer_get_stats(client_id: str | None = None) -> str:
    """Aggregate study stats (GET /api/stats)."""
    try:
        return await trainer.call("GET", "/api/stats", params=trainer.client_params(_cid(client_id)))
    except Exception as e:
        return _err(e)


@mcp.tool()
async def trainer_analyze_pgn_gaps(
    pgn: str,
    user_side: str,
    course_id: str | None = None,
    max_plies: int = 50,
) -> str:
    """
    Compare a pasted or imported PGN against the user's opening course lines.

    Use when they ask where they left their repertoire, or how a game deviated from a studied
    line. user_side must be 'white' or 'black'.
    """
    try:
        body: dict[str, Any] = {
            "pgn": pgn,
            "user_side": user_side,
            "max_plies": max_plies,
        }
        if course_id:
            body["course_id"] = course_id
        return await trainer.call("POST", "/api/opening/analyze-pgn", json_body=body)
    except Exception as e:
        return _err(e)


# --- Profile & dashboard ---


@mcp.tool()
async def trainer_get_dashboard(client_id: str | None = None) -> str:
    """
    User's study dashboard: daily ply goal progress, streak, and activity this week.

    Use for: "how am I doing on my goal", "my streak", "study activity this week".
    """
    try:
        return await trainer.call(
            "GET", "/api/profile/dashboard", params=trainer.client_params(_cid(client_id))
        )
    except Exception as e:
        return _err(e)


@mcp.tool()
async def trainer_set_daily_goal(daily_goal_plies: int, client_id: str | None = None) -> str:
    """Update daily ply goal (PATCH /api/profile/settings)."""
    try:
        return await trainer.call(
            "PATCH",
            "/api/profile/settings",
            params=trainer.client_params(_cid(client_id)),
            json_body={"daily_goal_plies": daily_goal_plies},
        )
    except Exception as e:
        return _err(e)


@mcp.tool()
async def trainer_get_intelligence_report(
    client_id: str | None = None,
    limit: int = 20,
) -> str:
    """
    Aggregated weaknesses and recommended study queue from analyzed games.

    Use for: "what should I study next", "my weaknesses", "study queue", "top mistakes",
    "patterns in my games". Includes mistake totals, common tactical motifs, and prioritized
    review items — not a substitute for fetching a single latest game from Chess.com.
    """
    try:
        params = {**trainer.client_params(_cid(client_id)), "limit": limit}
        return await trainer.call("GET", "/api/insights/players/me/report", params=params)
    except Exception as e:
        return _err(e)


@mcp.tool()
async def trainer_get_player_report(
    client_id: str | None = None,
    limit: int = 100,
) -> str:
    """
    Deep cross-game player report from stored intelligence snapshots (up to 500 games).

    Use for study planning, habit analysis, structure patterns, opening repertoire stats.
    Prefer over reading many PGNs. Fields: top_openings (canonical), structures_habits
    (name, games, record, score_pct, avg_accuracy per structure), phase_mistakes, mistake_totals,
    study_queue, insights.
    """
    try:
        params = {**trainer.client_params(_cid(client_id)), "limit": limit}
        return await trainer.call("GET", "/api/insights/players/me/player-report", params=params)
    except Exception as e:
        return _err(e)


@mcp.tool()
async def trainer_query_performance(
    client_id: str | None = None,
    color: str | None = None,
    time_class: str | None = None,
    source: str | None = None,
    since: str | None = None,
    until: str | None = None,
    opening: str | None = None,
    structure_id: str | None = None,
    min_games: int = 3,
) -> str:
    """
    Query how the user performs, sliced by filters — returns insights, not raw games.

    Use for: "which openings do I do well in", "how's my Sicilian as Black", "am I better
    in rapid or blitz", "which structures do I struggle with", "results since a date".

    Returns win/draw/loss, score %, average accuracy, and mistake rates broken down
    by_opening, by_variation, by_structure, by_color, by_time_class, by_phase, plus computed
    strengths and weaknesses (gated by min_games so small samples are not over-read).

    Filters (all optional): color ('white'|'black'), time_class ('rapid'|'blitz'|'bullet'|
    'daily'), source ('chesscom'|'lichess'), since/until ('YYYY-MM-DD'), opening (name or
    hierarchy substring, e.g. 'Sicilian'), structure_id (e.g. 'carlsbad', 'isolani').
    min_games: minimum sample to qualify as a strength/weakness (default 3).
    """
    try:
        params: dict[str, Any] = {**trainer.client_params(_cid(client_id)), "min_games": min_games}
        for key, val in (
            ("color", color),
            ("time_class", time_class),
            ("source", source),
            ("since", since),
            ("until", until),
            ("opening", opening),
            ("structure_id", structure_id),
        ):
            if val:
                params[key] = val
        return await trainer.call("GET", "/api/insights/players/me/performance", params=params)
    except Exception as e:
        return _err(e)


@mcp.tool()
async def trainer_query_player_data(
    spec: dict[str, Any],
    client_id: str | None = None,
) -> str:
    """
    **Preferred** for cross-game stats — one dynamic query instead of many fixed calls.

  Pass a JSON `spec` with:
  - `filters`: { color?, time_class?, source?, since?, until?, opening?, structure_id? }
  - `group_by`: opening | variation | structure | opening_tree | color | time_class
  - `split_by_color`: true → slices.all / slices.white / slices.black (never mix repertoire sides)
  - `limit` (default 500), `min_games`, `row_limit`, `include`: performance | player_report | study_queue

  Returns `slices` with grouped stats (record, score_pct, avg_accuracy), `opening_tree` when
  requested (opening row + nested variations), strengths/weaknesses, and optional study_queue.

  Example spec for opening table across library:
  {"filters": {}, "limit": 500, "split_by_color": true,
   "group_by": ["opening", "variation", "structure", "opening_tree"],
   "include": ["performance", "study_queue", "player_report"]}
    """
    try:
        params = trainer.client_params(_cid(client_id))
        return await trainer.call(
            "POST",
            "/api/insights/players/me/query",
            params=params,
            json_body=spec if isinstance(spec, dict) else {},
            timeout=120.0,
        )
    except Exception as e:
        return _err(e)


@mcp.tool()
async def trainer_rebuild_intelligence_snapshots(
    client_id: str | None = None,
    limit: int = 30,
) -> str:
    """Backfill per-game intelligence snapshots for analyzed games (POST .../rebuild-snapshots)."""
    try:
        params = {**trainer.client_params(_cid(client_id)), "limit": limit}
        return await trainer.call(
            "POST", "/api/insights/players/me/rebuild-snapshots", params=params, timeout=600.0
        )
    except Exception as e:
        return _err(e)


# --- Platform accounts & games ---


@mcp.tool()
async def trainer_lookup_platform(provider: str, username: str) -> str:
    """Look up Lichess or Chess.com profile (GET /api/profile/platforms/lookup). provider: lichess | chesscom."""
    try:
        params = {"provider": provider, "username": username}
        return await trainer.call("GET", "/api/profile/platforms/lookup", params=params)
    except Exception as e:
        return _err(e)


@mcp.tool()
async def trainer_list_platform_accounts(client_id: str | None = None) -> str:
    """List linked Lichess/Chess.com accounts (GET /api/profile/platforms)."""
    try:
        return await trainer.call("GET", "/api/profile/platforms", params=trainer.client_params(_cid(client_id)))
    except Exception as e:
        return _err(e)


@mcp.tool()
async def trainer_link_platform_account(
    provider: str,
    username: str,
    client_id: str | None = None,
) -> str:
    """Link a platform account (POST /api/profile/platforms)."""
    try:
        return await trainer.call(
            "POST",
            "/api/profile/platforms",
            params=trainer.client_params(_cid(client_id)),
            json_body={"provider": provider, "username": username},
        )
    except Exception as e:
        return _err(e)


@mcp.tool()
async def trainer_fetch_games(
    client_id: str | None = None,
    limit: int = 10,
    source: str | None = None,
    time_class: str | None = None,
    since_date: str | None = None,
    until_date: str | None = None,
    compact: bool = True,
) -> str:
    """
    List games already saved in the trainer from a past sync.

    Use when the user asks about games they have already imported, or wants a quick list without
    contacting Chess.com or Lichess again.

    Do NOT use when they ask for their latest, newest, or most recent game, or say they played
    since the last sync — those requests need a live pull from their linked account instead.

    Optional filters: source (chesscom/lichess), time_class, since_date/until_date (YYYY-MM-DD).
    Set compact=false for full fields.
    """
    try:
        data = await fetch_games(
            trainer,
            _cid(client_id),
            limit=limit,
            source=source,
            time_class=time_class,
            since_date=since_date,
            until_date=until_date,
            compact=compact,
        )
        return json.dumps(data, indent=2, default=str)
    except Exception as e:
        return _err(e)


@mcp.tool()
async def trainer_fetch_latest_game(
    client_id: str | None = None,
    account_id: int | None = None,
    sync_from_platform: bool = True,
    max_sync_games: int = 20,
    source: str | None = "chesscom",
    analyze: bool = True,
) -> str:
    """
    Primary tool when the user wants their latest or most recent game analyzed.

    Typical requests: "my last game", "most recent Chess.com game", "what happened in my
    latest rapid", "fetch and analyze my newest game", "game I just played".

    Contacts Chess.com or Lichess (sync_from_platform=true by default) to import anything played
    since the last sync, then returns the single newest game. When analyze=true (default), waits
    for Stockfish to finish and includes coach_brief (critical moments, accuracy, book exit,
    motifs) plus player_patterns from the intelligence report — not a "running" placeholder.
    Set sync_from_platform=false only if they explicitly want cache-only.
    """
    try:
        data = await fetch_latest_game(
            trainer,
            _cid(client_id),
            account_id=account_id,
            sync_from_platform=sync_from_platform,
            max_sync_games=max_sync_games,
            source=source,
            analyze=analyze,
        )
        return json.dumps(data, indent=2, default=str)
    except Exception as e:
        return _err(e)


@mcp.tool()
async def trainer_sync_and_fetch_games(
    client_id: str | None = None,
    account_id: int | None = None,
    max_games: int = 10,
    time_classes: list[str] | None = None,
    incremental: bool = False,
    analyze_after_sync: bool = True,
    source: str | None = None,
    time_class: str | None = None,
) -> str:
    """
    Import several recent games from a linked Chess.com or Lichess account, then return the list.

    Use when the user wants multiple recent games synced at once (e.g. "last 10 games",
    "sync my recent blitz games"), not a deep dive on a single latest game.

    incremental=false (default) re-checks recent games on the platform even if already cached.
    analyze_after_sync=true (default) queues Stockfish on newly imported games.
    """
    try:
        data = await sync_and_fetch_games(
            trainer,
            _cid(client_id),
            account_id=account_id,
            max_games=max_games,
            time_classes=time_classes,
            incremental=incremental,
            analyze_after_sync=analyze_after_sync,
            fetch_limit=max_games,
            source=source,
            time_class=time_class,
        )
        return json.dumps(data, indent=2, default=str)
    except Exception as e:
        return _err(e)


@mcp.tool()
async def trainer_summarize_recent_openings(
    client_id: str | None = None,
    limit: int = 10,
    sync_first: bool = False,
    account_id: int | None = None,
    source: str | None = None,
    time_class: str | None = None,
    include_intelligence: bool = True,
) -> str:
    """
    Summarize which openings the user has been playing across their recent games.

    Use for: "what openings have I been playing", "summarize my recent games", "opening
    repertoire from my last N games".

    Set sync_first=true when they may have played new games since the last sync (pulls from
    Chess.com/Lichess first). Returns frequency table, per-game rows, summary text, and
    optional weakness insights from analyzed games.
    """
    try:
        data = await summarize_recent_openings(
            trainer,
            _cid(client_id),
            limit=limit,
            sync_first=sync_first,
            account_id=account_id,
            max_sync_games=limit,
            source=source,
            time_class=time_class,
            include_intelligence=include_intelligence,
        )
        return json.dumps(data, indent=2, default=str)
    except Exception as e:
        return _err(e)


@mcp.tool()
async def trainer_delete_platform_account(
    account_id: int,
    client_id: str | None = None,
) -> str:
    """Unlink a Lichess/Chess.com account (DELETE /api/profile/platforms/{account_id})."""
    try:
        await trainer.get_json(
            "DELETE",
            f"/api/profile/platforms/{account_id}",
            params=trainer.client_params(_cid(client_id)),
        )
        return json.dumps({"ok": True, "deleted_account_id": account_id}, indent=2)
    except Exception as e:
        return _err(e)


@mcp.tool()
async def trainer_sync_games(
    account_id: int,
    client_id: str | None = None,
    max_games: int = 20,
    time_classes: list[str] | None = None,
    incremental: bool = False,
    analyze_after_sync: bool = True,
) -> str:
    """
    Import games from a linked Chess.com or Lichess account without returning analysis.

    Use when the user only wants to sync or refresh their game library. For "analyze my latest
    game", prefer the dedicated latest-game tool instead.
    """
    try:
        body: dict[str, Any] = {
            "max_games": max_games,
            "time_classes": time_classes or ["blitz", "rapid", "daily"],
            "incremental": incremental,
            "analyze_after_sync": analyze_after_sync,
        }
        return await trainer.call(
            "POST",
            f"/api/profile/platforms/{account_id}/sync",
            params=trainer.client_params(_cid(client_id)),
            json_body=body,
            timeout=300.0,
        )
    except Exception as e:
        return _err(e)


@mcp.tool()
async def trainer_list_imported_games(
    client_id: str | None = None,
    limit: int = 50,
    source: str | None = None,
    time_class: str | None = None,
) -> str:
    """List imported games with full fields. Same as fetch-games with compact=false; cache-only."""
    try:
        data = await fetch_games(
            trainer,
            _cid(client_id),
            limit=limit,
            source=source,
            time_class=time_class,
            compact=False,
        )
        return json.dumps(data, indent=2, default=str)
    except Exception as e:
        return _err(e)


@mcp.tool()
async def trainer_get_imported_game(game_id: int, client_id: str | None = None) -> str:
    """
    Full PGN and metadata for one imported game by id.

    Use when showing a game on the board or quoting exact moves. Usually obtain game_id from
    a prior sync or latest-game result.
    """
    try:
        return await trainer.call(
            "GET",
            f"/api/profile/games/{game_id}",
            params=trainer.client_params(_cid(client_id)),
        )
    except Exception as e:
        return _err(e)


@mcp.tool()
async def trainer_get_game_analysis(
    game_id: int,
    client_id: str | None = None,
    summary_only: bool = True,
    wait_for_completion: bool = True,
) -> str:
    """
    Get Stockfish analysis for a game you already know the id of (from a prior tool result).

    Use after listing or syncing games when the user wants mistakes, accuracy, or move-by-move
    review for a specific game_id.     Waits until analysis finishes (default) instead of returning
    "running". summary_only=true (default) returns a structured coach_brief with critical_moments,
    accuracy, phases, book exit, and motifs; false returns full raw detail.
    """
    try:
        cid = _cid(client_id)
        if wait_for_completion:
            raw = await wait_for_game_analysis(trainer, cid, game_id)
        else:
            raw = await trainer.get_json(
                "GET",
                f"/api/profile/games/{game_id}/analysis",
                params=trainer.client_params(cid),
            )
        if summary_only and isinstance(raw, dict) and raw.get("detail"):
            provider = os.environ.get("CHAT_PROVIDER_USERNAME", "").strip() or None
            brief = (
                format_analysis_summary(raw["detail"], provider_username=provider)
                if raw.get("status") == "ready"
                else _summarize_analysis(raw["detail"])
            )
            return json.dumps(
                {
                    "status": raw.get("status"),
                    "coach_brief": brief,
                    "summary": brief,
                },
                indent=2,
                default=str,
            )
        return json.dumps(raw, indent=2, default=str)
    except Exception as e:
        return _err(e)


@mcp.tool()
async def trainer_run_game_analysis(
    game_id: int,
    client_id: str | None = None,
    rerun: bool = False,
    wait_for_completion: bool = True,
) -> str:
    """
    Run Stockfish analysis on an imported game and wait for the full report (default).

    Use when the user asks to analyze a specific game. Returns completed insights, not a
    "please refresh" running status.
    """
    try:
        cid = _cid(client_id)
        params = {**trainer.client_params(cid), "rerun": rerun}
        await trainer.get_json(
            "POST",
            f"/api/profile/games/{game_id}/analyze",
            params=params,
            timeout=60.0,
        )
        if not wait_for_completion:
            return json.dumps({"status": "started", "game_id": game_id}, indent=2)
        raw = await wait_for_game_analysis(trainer, cid, game_id)
        if isinstance(raw, dict) and raw.get("detail"):
            provider = os.environ.get("CHAT_PROVIDER_USERNAME", "").strip() or None
            return json.dumps(
                {
                    "status": raw.get("status"),
                    "summary": format_analysis_summary(
                        raw["detail"], provider_username=provider
                    ),
                },
                indent=2,
                default=str,
            )
        return json.dumps(raw, indent=2, default=str)
    except Exception as e:
        return _err(e)


@mcp.tool()
async def trainer_run_batch_analysis(
    client_id: str | None = None,
    game_ids: list[int] | None = None,
    limit: int = 20,
    rerun: bool = False,
    only_unanalyzed: bool = True,
) -> str:
    """Queue batch Stockfish analysis (POST /api/profile/games/analyze-batch)."""
    try:
        body: dict[str, Any] = {
            "limit": limit,
            "rerun": rerun,
            "only_unanalyzed": only_unanalyzed,
        }
        if game_ids:
            body["game_ids"] = game_ids
        return await trainer.call(
            "POST",
            "/api/profile/games/analyze-batch",
            params=trainer.client_params(_cid(client_id)),
            json_body=body,
            timeout=30.0,
        )
    except Exception as e:
        return _err(e)


@mcp.tool()
async def trainer_get_batch_analysis_status(client_id: str | None = None) -> str:
    """Poll batch analysis progress (GET /api/profile/games/analysis-batch)."""
    try:
        return await trainer.call(
            "GET",
            "/api/profile/games/analysis-batch",
            params=trainer.client_params(_cid(client_id)),
        )
    except Exception as e:
        return _err(e)


# --- Chessapp analyzer ---


@mcp.tool()
async def analyzer_list_games() -> str:
    """List games in the analyzer database (GET /api/games)."""
    try:
        return await analyzer.call("GET", "/api/analysis/games")
    except Exception as e:
        return _err(e)


@mcp.tool()
async def analyzer_import_pgn(
    pgn: str,
    source: str = "mcp",
    client_id: str | None = None,
    user_id: int | None = None,
    auto_analyze: bool = True,
) -> str:
    """Import PGN into analyzer (POST /api/games/import). Returns game_id."""
    try:
        uid = user_id
        if uid is None:
            uid = await analyzer.resolve_user_id(_cid(client_id))
        body = {
            "user_id": uid,
            "pgn": pgn,
            "source": source,
            "auto_analyze": auto_analyze,
        }
        return await analyzer.call("POST", "/api/analysis/games/import", json_body=body, timeout=120.0)
    except Exception as e:
        return _err(e)


async def _resolve_analysis_game_id(game_id: int, client_id: str | None) -> int:
    """
    Accept either imported_games.id (games library) or analysis.games.id.
    Chess.com URL numeric ids are not valid — use trainer_fetch_latest_game / games list.
    """
    if client_id:
        try:
            row = await trainer.get_json(
                "GET",
                f"/api/games/{game_id}",
                params=trainer.client_params(_cid(client_id)),
            )
            run_id = row.get("analysis_run_id")
            if run_id is not None:
                run = await analyzer.get_json(
                    "GET",
                    f"/api/analysis/runs/{run_id}",
                    params={"include_detail": "true"},
                )
                detail = run.get("detail")
                if isinstance(detail, dict) and detail.get("id"):
                    return int(detail["id"])
        except ApiError as e:
            if e.status != 404:
                raise
    return game_id


@mcp.tool()
async def analyzer_get_game(
    game_id: int,
    enrich_opening: bool = True,
    include_themes: bool = True,
    summary_only: bool = True,
    client_id: str | None = None,
) -> str:
    """
    Get Stockfish analysis for a game.

    Pass imported_games.id from the games library (with client_id) or the internal analysis game id.
    Do not use Chess.com/Lichess URL numbers — they are not analysis ids.
    """
    try:
        if client_id:
            res = await trainer.get_json(
                "GET",
                f"/api/games/{game_id}/analysis",
                params=trainer.client_params(_cid(client_id)),
            )
            status = (res.get("status") or "").lower()
            if status in ("running", "pending"):
                return json.dumps(
                    {
                        "status": status,
                        "analysis_run_id": res.get("analysis_run_id"),
                        "message": res.get("message"),
                    },
                    indent=2,
                )
            if status == "error":
                return json.dumps({"status": "error", "message": res.get("message")}, indent=2)
            if res.get("detail"):
                raw = res["detail"]
                if summary_only and isinstance(raw, dict):
                    return json.dumps(_summarize_analysis(raw), indent=2, default=str)
                return json.dumps(raw, indent=2, default=str)

        analysis_id = await _resolve_analysis_game_id(game_id, client_id)
        params = {
            "enrich_opening": str(enrich_opening).lower(),
            "include_themes": str(include_themes).lower(),
            "enrich_structures": "true",
        }
        raw = await analyzer.get_json("GET", f"/api/analysis/games/{analysis_id}", params=params)
        if summary_only and isinstance(raw, dict):
            return json.dumps(_summarize_analysis(raw), indent=2, default=str)
        return json.dumps(raw, indent=2, default=str)
    except Exception as e:
        return _err(e)


@mcp.tool()
async def analyzer_run_stockfish(
    game_id: int,
    client_id: str | None = None,
    rerun: bool = False,
) -> str:
    """Queue Stockfish analysis for an imported game (POST /api/games/{id}/analyze). Long-running."""
    try:
        params = trainer.client_params(_cid(client_id))
        if rerun:
            params["rerun"] = "true"
        return await trainer.call(
            "POST",
            f"/api/games/{game_id}/analyze",
            params=params,
            timeout=600.0,
        )
    except Exception as e:
        return _err(e)


@mcp.tool()
async def analyzer_get_opening(position: str) -> str:
    """
    Lichess opening explorer stats for a position (GET /api/opening).
    position: FEN from parse_line_position or search_opening_theory position — not invented.
    """
    try:
        return await analyzer.call("GET", "/api/analysis/opening", params={"position": position})
    except Exception as e:
        return _err(e)


@mcp.tool()
def search_opening_theory(query: str, top_k: int = 3) -> str:
    """
    Search Wikibooks opening theory (plans, named lines, transpositions) by move
    sequence or opening name.

    Use when the user asks about an opening variation, ideas/plans in a line,
    what to play after a move sequence, or named systems (Benko, Najdorf, etc.).

    When the query includes moves from 1., the response includes a ``position`` object
    (fen, side_to_move, legal_moves_san). Use that FEN for all follow-up tools — never
    invent a different FEN. For "what to play after …", include that move in the query / moves_text.

    For popularity/win rates use analyzer_get_opening (needs the position FEN).
    Not for legality alone — use parse_line_position or trainer_try_move.

    query: full move sequence from move 1, opening name, or "Name: 9...Nxd4" for fragments.
    top_k: number of variations to return (default 3)
    """
    return search_opening_theory_json(query, top_k=max(1, min(top_k, 8)))


@mcp.tool()
def insights_search_theory(query: str, top_k: int = 3) -> str:
    """
    Search Wikibooks opening theory (same index as search_opening_theory).
    Use for plans, named lines, and transpositions from move lists or opening names.
    """
    return search_opening_theory_json(query, top_k=max(1, min(top_k, 8)))


@mcp.tool()
async def insights_position_brief(
    fen: str,
    query: str | None = None,
    include_theory: bool = True,
) -> str:
    """
    Narrative position brief: pawn structures + optional Wikibooks theory (POST /api/insights/positions/brief).
    fen: authoritative FEN from parse_line_position or the board — do not invent.
    query: optional move list or opening name for theory RAG
    """
    try:
        body = {"fen": fen.strip(), "include_theory": include_theory}
        if query:
            body["query"] = query
        return await trainer.call(
            "POST",
            "/api/insights/positions/brief",
            json_body=body,
            timeout=60.0,
        )
    except Exception as e:
        return _err(e)


@mcp.tool()
def parse_line_position(
    moves_text: str,
    starting_fen: str | None = None,
    title: str | None = None,
) -> str:
    """
    Parse a move sequence into authoritative FEN, side to move, and legal moves.

    Call this (or search_opening_theory with the same moves) before claiming a move is
    legal/illegal or recommending a concrete move. Never make up FEN strings.

    moves_text: full SAN line from move 1 through the position asked about
    starting_fen: optional non-standard start (default: initial position)
    title: optional label for the coach board attachment
    """
    return parse_line_position_json(moves_text, starting_fen=starting_fen, title=title)


@mcp.tool()
def analyze_pawn_structure(
    position: str,
    query: str | None = None,
    top_n: int = 3,
    min_confidence: float = 0.55,
) -> str:
    """
    Classify pawn structure from a FEN and return teaching excerpts from the structure corpus.

    Uses pawn placement only (not opening names). Includes position_features (isolated/doubled/
    passed pawns, open files, etc.) for explaining a position. RAG over structures/*.txt.
    Use for position/plan questions — not for full game review (use game analysis tools).

    position: FEN string (or use parse_line_position first to get FEN from a move list)
    query: optional natural-language focus (e.g. user question); improves RAG excerpts
    top_n: max structures to return with excerpts (default 3)
    min_confidence: minimum classifier confidence to include a hit (default 0.55)
    """
    try:
        return analyze_pawn_structure_json(
            position,
            query=query,
            top_n=max(1, min(top_n, 5)),
            min_confidence=min_confidence,
        )
    except Exception as e:
        return _err(e)


@mcp.tool()
def search_structure_theory(
    query: str,
    position: str | None = None,
    structure_ids: list[str] | None = None,
    top_k: int = 4,
) -> str:
    """
    Search pawn-structure teaching text (structures/ corpus only).

    Always filters by FEN classification when position is given; optional structure_ids
    further narrow results. Use for plan/strategy questions when analyze_pawn_structure
    excerpts are not enough.

    query: what to find (e.g. "minority attack plans", "blockade on d5")
    position: FEN — classifies first, then searches only matching structure docs
    structure_ids: optional explicit ids (e.g. isolani, carlsbad)
    top_k: number of chunks to return
    """
    try:
        return search_structure_theory_json(
            query,
            fen=position,
            structure_ids=structure_ids,
            top_k=max(1, min(top_k, 8)),
        )
    except Exception as e:
        return _err(e)


@mcp.tool()
async def verify_opening_move(
    move_san: str,
    fen: str | None = None,
    moves_text: str | None = None,
    line_id: str | None = None,
    played_san: list[str] | None = None,
    theory_lines: list[str] | None = None,
) -> str:
    """
    Verify a concrete move before recommending it to the user.

    Ladder: legal → your study line (if line_id + played_san) → Wikibooks theory lines
    → Lichess master book → Stockfish multipv.

    Call this whenever you want to suggest a specific move. If verdict is `reject`, do not
    present that move as best; cite engine/book alternatives from the tool output.

    Prefer moves_text (full line including the last move played) over fen — the server
    parses the line and ignores a mismatched fen. Use theory_lines from
    search_opening_theory ``theory_lines_for_verify`` or each result's moves_san.

    move_san: the move for the side to move *next* (not a move already in moves_text)
    moves_text: full numbered line including the last move played
    fen: optional; only if moves_text omitted — from tool position, never guessed
    line_id: study line id when the chat has an attached line board
    played_san: moves already played on that line (from the line board)
    theory_lines: move sequences from the latest search_opening_theory results
    """
    try:
        return await verify_opening_move_json(
            fen,
            move_san,
            moves_text=moves_text,
            line_id=line_id,
            played_san=played_san,
            theory_lines=theory_lines,
            trainer=trainer,
            analyzer=analyzer,
        )
    except Exception as e:
        return _err(e)


@mcp.tool()
async def analyzer_process_game(game_id: int, background: bool = True) -> str:
    """Full insights pipeline: Stockfish, mistakes, opening, phases (POST /api/games/{id}/process)."""
    try:
        return await analyzer.call(
            "POST",
            f"/api/games/{game_id}/process",
            params={"background": str(background).lower()},
            timeout=600.0,
        )
    except Exception as e:
        return _err(e)


@mcp.tool()
async def analyzer_tag_mistakes(game_id: int) -> str:
    """Tag move quality (blunder/mistake/etc.) for an analyzed game (POST /api/games/{id}/tag-mistakes)."""
    try:
        return await analyzer.call("POST", f"/api/games/{game_id}/tag-mistakes", timeout=120.0)
    except Exception as e:
        return _err(e)


@mcp.tool()
async def analyzer_lookup_external_profile(provider: str, username: str) -> str:
    """Look up Lichess/Chess.com profile via analyzer API (GET /api/external/profile)."""
    try:
        params = {"provider": provider, "username": username}
        return await analyzer.call("GET", "/api/external/profile", params=params)
    except Exception as e:
        return _err(e)


@mcp.tool()
async def analyzer_list_connected_accounts(
    client_id: str | None = None,
    user_id: int | None = None,
) -> str:
    """List connected accounts for analyzer user (GET /api/users/{user_id}/connected-accounts)."""
    try:
        uid = user_id
        if uid is None:
            uid = await analyzer.resolve_user_id(_cid(client_id))
        return await analyzer.call("GET", f"/api/users/{uid}/connected-accounts")
    except Exception as e:
        return _err(e)


@mcp.tool()
async def analyzer_predict_themes(fen: str) -> str:
    """Predict tactical themes for a FEN via ChessGrammar (POST /api/themes/predict)."""
    try:
        return await analyzer.call("POST", "/api/analysis/themes/predict", json_body={"fen": fen})
    except Exception as e:
        return _err(e)


# --- Chess prep (user repertoire lines) ---


@mcp.tool()
async def prep_list_lines(client_id: str | None = None, q: str | None = None) -> str:
    """List the user's saved chess prep lines (GET /api/prep/lines). Pass client_id."""
    try:
        params: dict[str, Any] = {"client_id": _cid(client_id)}
        if q:
            params["q"] = q
        return await trainer.call("GET", "/api/prep/lines", params=params)
    except Exception as e:
        return _err(e)


@mcp.tool()
async def prep_get_line(line_id: str, client_id: str | None = None) -> str:
    """Get a prep line with moves, per-step comments, and training progress (GET /api/prep/lines/{id})."""
    try:
        return await trainer.call(
            "GET",
            f"/api/prep/lines/{line_id}",
            params={"client_id": _cid(client_id)},
        )
    except Exception as e:
        return _err(e)


@mcp.tool()
async def prep_create_line(
    name: str,
    client_id: str | None = None,
    side: str = "white",
    tree: dict[str, Any] | None = None,
    moves_san: list[str] | None = None,
    steps: list[dict[str, Any]] | None = None,
    starting_fen: str | None = None,
    notes: str = "",
    tags: list[str] | None = None,
) -> str:
    """Create a prep variation tree. Prefer `tree` (root with children edges); or flat moves_san/steps. POST /api/prep/lines."""
    try:
        body: dict[str, Any] = {
            "client_id": _cid(client_id),
            "name": name,
            "side": side,
            "notes": notes,
            "tags": tags or [],
        }
        if tree is not None:
            body["tree"] = tree
        if moves_san:
            body["moves_san"] = moves_san
        if steps:
            body["steps"] = steps
        if starting_fen:
            body["starting_fen"] = starting_fen
        return await trainer.call("POST", "/api/prep/lines", json_body=body)
    except Exception as e:
        return _err(e)


@mcp.tool()
async def prep_update_line(
    line_id: str,
    client_id: str | None = None,
    name: str | None = None,
    side: str | None = None,
    tree: dict[str, Any] | None = None,
    moves_san: list[str] | None = None,
    steps: list[dict[str, Any]] | None = None,
    starting_fen: str | None = None,
    notes: str | None = None,
    tags: list[str] | None = None,
) -> str:
    """Update a prep variation tree (branches, comments). PATCH /api/prep/lines/{id}."""
    try:
        body: dict[str, Any] = {"client_id": _cid(client_id)}
        if name is not None:
            body["name"] = name
        if side is not None:
            body["side"] = side
        if tree is not None:
            body["tree"] = tree
        if moves_san is not None:
            body["moves_san"] = moves_san
        if steps is not None:
            body["steps"] = steps
        if starting_fen is not None:
            body["starting_fen"] = starting_fen
        if notes is not None:
            body["notes"] = notes
        if tags is not None:
            body["tags"] = tags
        return await trainer.call("PATCH", f"/api/prep/lines/{line_id}", json_body=body)
    except Exception as e:
        return _err(e)


@mcp.tool()
async def prep_delete_line(line_id: str, client_id: str | None = None) -> str:
    """Delete a saved prep line (DELETE /api/prep/lines/{id})."""
    try:
        return await trainer.call(
            "DELETE",
            f"/api/prep/lines/{line_id}",
            params={"client_id": _cid(client_id)},
        )
    except Exception as e:
        return _err(e)


@mcp.tool()
async def prep_import_pgn(
    pgn: str,
    client_id: str | None = None,
    name: str = "Imported prep line",
    side: str = "white",
    notes: str = "",
    tags: list[str] | None = None,
) -> str:
    """Import a PGN into a new prep line (comments preserved). POST /api/prep/pgn/import."""
    try:
        return await trainer.call(
            "POST",
            "/api/prep/pgn/import",
            json_body={
                "client_id": _cid(client_id),
                "pgn": pgn,
                "name": name,
                "side": side,
                "notes": notes,
                "tags": tags or [],
            },
        )
    except Exception as e:
        return _err(e)


@mcp.tool()
async def prep_export_pgn(line_id: str, client_id: str | None = None) -> str:
    """Export a prep line as PGN text with comments (GET /api/prep/lines/{id}/export.pgn)."""
    try:
        return await trainer.call(
            "GET",
            f"/api/prep/lines/{line_id}/export.pgn",
            params={"client_id": _cid(client_id)},
        )
    except Exception as e:
        return _err(e)


@mcp.tool()
async def prep_opening_state(
    line_id: str,
    client_id: str | None = None,
    played_san: list[str] | None = None,
    mode: str = "learn",
    start_at_index: int | None = None,
    max_plies: int | None = None,
) -> str:
    """Training state for a prep line (POST /api/prep/lines/{id}/state). Same shape as repertoire opening state."""
    try:
        body: dict[str, Any] = {
            "client_id": _cid(client_id),
            "played_san": played_san or [],
            "mode": mode,
        }
        if start_at_index is not None:
            body["start_at_index"] = start_at_index
        if max_plies is not None:
            body["max_plies"] = max_plies
        return await trainer.call("POST", f"/api/prep/lines/{line_id}/state", json_body=body)
    except Exception as e:
        return _err(e)


def main() -> None:
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
