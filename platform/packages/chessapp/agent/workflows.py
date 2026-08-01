"""Composite workflows built from trainer API calls (orchestration only)."""

from __future__ import annotations

from collections import Counter
from typing import Any

from .analysis_wait import build_coach_game_brief, wait_for_game_analysis
from .client import TrainerClient


async def resolve_platform_account_id(
    tc: TrainerClient,
    client_id: str,
    account_id: int | None,
) -> int:
    data = await tc.get_json("GET", "/api/profile/platforms", params=tc.client_params(client_id))
    accounts = data.get("accounts") or []
    if not accounts:
        raise ValueError(
            "No linked Lichess/Chess.com account. Use trainer_link_platform_account first."
        )
    if account_id is not None:
        if not any(a.get("id") == account_id for a in accounts):
            raise ValueError(f"account_id {account_id} not found for this client")
        return account_id
    return int(accounts[0]["id"])


async def fetch_games(
    tc: TrainerClient,
    client_id: str,
    *,
    limit: int = 10,
    source: str | None = None,
    time_class: str | None = None,
    since_date: str | None = None,
    until_date: str | None = None,
    compact: bool = False,
) -> dict[str, Any]:
    params: dict[str, Any] = {**tc.client_params(client_id), "limit": limit}
    if source:
        params["source"] = source
    if time_class:
        params["time_class"] = time_class
    if since_date:
        params["since_date"] = since_date
    if until_date:
        params["until_date"] = until_date

    data = await tc.get_json("GET", "/api/games", params=params)
    games = data.get("games") or []
    if compact:
        games = [_compact_game(g) for g in games]
    return {"count": len(games), "games": games}


def _compact_game(g: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": g.get("id"),
        "source": g.get("source"),
        "white": g.get("white_player"),
        "black": g.get("black_player"),
        "result": g.get("result"),
        "opening": g.get("opening_name") or "Unknown",
        "time_class": g.get("time_class"),
        "played_at": g.get("played_at"),
        "analysis_complete": g.get("analysis_complete"),
    }


async def fetch_latest_game(
    tc: TrainerClient,
    client_id: str,
    *,
    account_id: int | None = None,
    sync_from_platform: bool = True,
    max_sync_games: int = 20,
    source: str | None = "chesscom",
    analyze: bool = True,
) -> dict[str, Any]:
    """
    Pull fresh games from Chess.com/Lichess, then return the single most recently played game.
    Always hits the platform API when sync_from_platform=True (default).
    """
    sync_stats: dict[str, Any] | None = None
    if sync_from_platform:
        # Sync only — batch-analyzing every imported game blocks chat for minutes.
        sync_result = await sync_and_fetch_games(
            tc,
            client_id,
            account_id=account_id,
            max_games=min(max_sync_games, 10),
            incremental=True,
            analyze_after_sync=True,
            fetch_limit=min(max_sync_games, 10),
            source=source,
        )
        sync_stats = sync_result.get("sync")

    payload = await fetch_games(
        tc,
        client_id,
        limit=1,
        source=source,
        compact=False,
    )
    games = payload.get("games") or []
    if not games:
        return {
            "game": None,
            "sync": sync_stats,
            "message": (
                "No games found after sync. Link Chess.com/Lichess under Account, "
                "or play a rated game and try again."
            ),
        }

    game = games[0]
    result: dict[str, Any] = {
        "game": game,
        "sync": sync_stats,
    }
    game_id = game.get("id")
    if game_id and analyze:
        try:
            analysis = await wait_for_game_analysis(tc, client_id, int(game_id))
            status = (analysis.get("status") or "").lower()
            if status == "ready" and isinstance(analysis.get("detail"), dict):
                detail = analysis["detail"]
                provider = (
                    str(game.get("provider_username") or game.get("username") or "").strip()
                    or None
                )
                coach_brief = build_coach_game_brief(
                    detail, provider_username=provider
                )
                result["analysis"] = {
                    "status": "ready",
                    "coach_brief": coach_brief,
                    "summary": coach_brief,
                }
                try:
                    game_row = await tc.get_json(
                        "GET",
                        f"/api/profile/games/{game_id}",
                        params=tc.client_params(client_id),
                    )
                    if isinstance(game_row, dict) and game_row.get("intelligence_snapshot"):
                        result["intelligence_snapshot"] = game_row["intelligence_snapshot"]
                except Exception:
                    pass
                try:
                    intel = await tc.get_json(
                        "GET",
                        "/api/profile/intelligence/report",
                        params={**tc.client_params(client_id), "limit": 10},
                    )
                    if isinstance(intel, dict):
                        result["player_patterns"] = {
                            "insights": intel.get("insights"),
                            "mistake_totals": intel.get("mistake_totals"),
                            "top_motifs": intel.get("top_motifs"),
                            "study_queue": (intel.get("study_queue") or [])[:5],
                        }
                except Exception:
                    pass
            else:
                result["analysis"] = analysis
        except Exception as e:
            result["analysis_error"] = str(e)
    return result


async def sync_and_fetch_games(
    tc: TrainerClient,
    client_id: str,
    *,
    account_id: int | None = None,
    max_games: int = 10,
    time_classes: list[str] | None = None,
    incremental: bool = False,
    analyze_after_sync: bool = True,
    fetch_limit: int | None = None,
    source: str | None = None,
    time_class: str | None = None,
) -> dict[str, Any]:
    acct_id = await resolve_platform_account_id(tc, client_id, account_id)
    sync_body: dict[str, Any] = {
        "max_games": max_games,
        "time_classes": time_classes or ["blitz", "rapid", "daily"],
        "incremental": incremental,
        "analyze_after_sync": analyze_after_sync,
    }
    sync_stats = await tc.get_json(
        "POST",
        f"/api/profile/platforms/{acct_id}/sync",
        params=tc.client_params(client_id),
        json_body=sync_body,
        timeout=300.0,
    )
    games_payload = await fetch_games(
        tc,
        client_id,
        limit=fetch_limit or max_games,
        source=source,
        time_class=time_class,
        compact=True,
    )
    return {
        "account_id": acct_id,
        "sync": sync_stats,
        "games": games_payload["games"],
        "game_count": games_payload["count"],
    }


def _opening_summary_from_games(games: list[dict[str, Any]]) -> dict[str, Any]:
    counter: Counter[str] = Counter()
    rows: list[dict[str, Any]] = []
    for g in games:
        opening = (g.get("opening_name") or g.get("opening") or "Unknown").strip() or "Unknown"
        counter[opening] += 1
        rows.append(
            {
                "game_id": g.get("id"),
                "opening": opening,
                "result": g.get("result"),
                "white": g.get("white_player") or g.get("white"),
                "black": g.get("black_player") or g.get("black"),
                "time_class": g.get("time_class"),
                "played_at": g.get("played_at"),
                "analyzed": g.get("analysis_complete"),
            }
        )

    by_freq = [{"opening": name, "count": count} for name, count in counter.most_common()]
    lines = []
    if by_freq:
        top = ", ".join(f"{x['opening']} ({x['count']})" for x in by_freq[:5])
        lines.append(f"Openings across {len(games)} game(s): {top}.")
    else:
        lines.append("No games to summarize.")

    return {
        "game_count": len(games),
        "openings_by_frequency": by_freq,
        "games": rows,
        "summary_text": " ".join(lines),
    }


async def summarize_recent_openings(
    tc: TrainerClient,
    client_id: str,
    *,
    limit: int = 10,
    sync_first: bool = False,
    account_id: int | None = None,
    max_sync_games: int | None = None,
    source: str | None = None,
    time_class: str | None = None,
    include_intelligence: bool = True,
) -> dict[str, Any]:
    """
    Fetch latest cached games and summarize openings played.
    Optionally sync from platform first to pull fresh games.
    """
    sync_block: dict[str, Any] | None = None
    if sync_first:
        sync_block = await sync_and_fetch_games(
            tc,
            client_id,
            account_id=account_id,
            max_games=max_sync_games or limit,
            fetch_limit=limit,
            source=source,
            time_class=time_class,
        )
        games = sync_block["games"]
        # games already compact
        opening_part = _opening_summary_from_games(
            [
                {
                    "id": g["id"],
                    "opening_name": g.get("opening"),
                    "result": g.get("result"),
                    "white_player": g.get("white"),
                    "black_player": g.get("black"),
                    "time_class": g.get("time_class"),
                    "played_at": g.get("played_at"),
                    "analysis_complete": g.get("analysis_complete"),
                }
                for g in games
            ]
        )
    else:
        payload = await fetch_games(
            tc,
            client_id,
            limit=limit,
            source=source,
            time_class=time_class,
            compact=False,
        )
        games = payload["games"]
        opening_part = _opening_summary_from_games(games)

    intel_block: dict[str, Any] | None = None
    if include_intelligence:
        try:
            intel_block = await tc.get_json(
                "GET",
                "/api/profile/intelligence/report",
                params={**tc.client_params(client_id), "limit": max(limit, 20)},
            )
        except Exception:
            intel_block = None

    if intel_block and intel_block.get("top_openings"):
        classified = intel_block["top_openings"]
        opening_part["classified_openings_from_analysis"] = classified
        if classified:
            extra = ", ".join(f"{x['name']} ({x['count']})" for x in classified[:5])
            opening_part["summary_text"] += f" Classified from analysis: {extra}."

    result: dict[str, Any] = {
        **opening_part,
        "hint": (
            "Games come from the trainer cache. Use sync_first=true to pull latest from "
            "Lichess/Chess.com before summarizing."
        ),
    }
    if sync_block:
        result["sync"] = sync_block["sync"]
    if intel_block:
        result["intelligence_insights"] = intel_block.get("insights") or []
        result["mistake_totals"] = intel_block.get("mistake_totals")
    return result
