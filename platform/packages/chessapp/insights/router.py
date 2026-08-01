"""Insights API — player reports and position briefs."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from chessapp.games.models import ImportedGame
from chessapp.insights.intelligence_report import build_intelligence_report
from chessapp.insights.performance_query import build_performance_query
from chessapp.insights.player_data_query import build_player_data_query
from chessapp.insights.player_report import build_player_report
from chessapp.insights.intelligence_snapshot import refresh_snapshot_for_game
from chessapp.insights.position_brief import build_position_brief
from chessapp.insights.snapshot_service import load_snapshot
from chessapp.shared.database import get_db

router = APIRouter(prefix="/api/insights", tags=["insights"])


class IntelligenceReportResponse(BaseModel):
    report: dict


class PositionBriefRequest(BaseModel):
    fen: str = Field(..., min_length=10)
    query: str | None = None
    include_theory: bool = True


class PositionBriefResponse(BaseModel):
    fen: str
    brief: dict


class PlayerDataQueryRequest(BaseModel):
    """Composable library query — filters, group_by, color slices."""

    filters: dict = Field(default_factory=dict)
    limit: int = Field(500, ge=1, le=1000)
    min_games: int = Field(3, ge=1, le=50)
    group_by: list[str] = Field(
        default_factory=lambda: ["opening", "variation", "structure", "opening_tree"]
    )
    split_by_color: bool = False
    include: list[str] = Field(default_factory=lambda: ["performance", "study_queue"])
    row_limit: int = Field(20, ge=1, le=50)


@router.get("/players/me/report")
def intelligence_report(
    client_id: str = Query(...),
    limit: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
) -> dict:
    """Flat intelligence report (insights, study_queue, mistake_totals)."""
    return build_intelligence_report(db, client_id, limit=limit)


@router.get("/players/me/player-report")
def player_report(
    client_id: str = Query(...),
    limit: int = Query(100, ge=1, le=500),
    db: Session = Depends(get_db),
) -> dict:
    """Full cross-game player report (snapshots aggregate, up to 500 games)."""
    return build_player_report(db, client_id, limit=limit)


@router.get("/players/me/performance")
def performance_query(
    client_id: str = Query(...),
    color: str | None = Query(None, description="white | black"),
    time_class: str | None = Query(None, description="rapid | blitz | bullet | daily"),
    source: str | None = Query(None, description="chesscom | lichess"),
    since: str | None = Query(None, description="YYYY-MM-DD"),
    until: str | None = Query(None, description="YYYY-MM-DD"),
    opening: str | None = Query(None, description="opening name / hierarchy substring"),
    structure_id: str | None = Query(None, description="e.g. carlsbad, isolani"),
    min_games: int = Query(3, ge=1, le=50),
    limit: int = Query(500, ge=1, le=1000),
    db: Session = Depends(get_db),
) -> dict:
    """Filterable performance insights (strengths/weaknesses) from stored snapshots."""
    return build_performance_query(
        db,
        client_id,
        color=color,
        time_class=time_class,
        source=source,
        since=since,
        until=until,
        opening=opening,
        structure_id=structure_id,
        min_games=min_games,
        limit=limit,
    )


@router.post("/players/me/query")
def player_data_query(
    body: PlayerDataQueryRequest,
    client_id: str = Query(...),
    db: Session = Depends(get_db),
) -> dict:
    """
    Dynamic player-data query: filters + group_by + optional color slices.

    Use for coach/agent requests that need opening trees, structure stats, study queue, etc.
    in one round trip instead of many fixed recipes.
    """
    return build_player_data_query(db, client_id, body.model_dump())


@router.post("/players/me/rebuild-snapshots")
def rebuild_snapshots(
    client_id: str = Query(...),
    limit: int = Query(100, ge=1, le=500),
    db: Session = Depends(get_db),
) -> dict:
    from sqlalchemy import select

    games = list(
        db.execute(
            select(ImportedGame)
            .where(
                ImportedGame.client_id == client_id.strip(),
                ImportedGame.analysis_complete.is_(True),
            )
            .order_by(ImportedGame.played_at.desc().nullslast(), ImportedGame.created_at.desc())
            .limit(limit)
        )
        .scalars()
        .all()
    )
    rebuilt = 0
    failed = 0
    for g in games:
        try:
            refresh_snapshot_for_game(db, g)
            rebuilt += 1
        except Exception:
            failed += 1
            continue
    db.commit()
    return {
        "status": "ok",
        "rebuilt": rebuilt,
        "failed": failed,
        "total": len(games),
        "message": f"Rebuilt {rebuilt} snapshot(s); {failed} failed.",
    }


@router.get("/games/snapshots/{imported_game_id}")
def game_snapshot(
    imported_game_id: int,
    client_id: str = Query(...),
    db: Session = Depends(get_db),
) -> dict:
    game = db.get(ImportedGame, imported_game_id)
    if not game or game.client_id != client_id.strip():
        raise HTTPException(status_code=404, detail="Game not found")
    snap = load_snapshot(db, game)
    if not snap:
        raise HTTPException(status_code=404, detail="No snapshot; run analysis first")
    return snap


@router.post("/games/snapshots/{imported_game_id}/rebuild")
def rebuild_game_snapshot(
    imported_game_id: int,
    client_id: str = Query(...),
    db: Session = Depends(get_db),
) -> dict:
    game = db.get(ImportedGame, imported_game_id)
    if not game or game.client_id != client_id.strip():
        raise HTTPException(status_code=404, detail="Game not found")
    if not game.analysis_complete:
        raise HTTPException(status_code=400, detail="Game analysis not complete")
    try:
        refresh_snapshot_for_game(db, game)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e)) from e
    db.commit()
    snap = load_snapshot(db, game)
    return {"status": "ok", "imported_game_id": imported_game_id, "snapshot": snap}


@router.get("/opening-theory/search")
def opening_theory_search(
    q: str = Query(..., min_length=1),
    top_k: int = Query(3, ge=1, le=8),
) -> dict:
    """
    Wikibooks opening-theory RAG (hybrid keyword + embeddings).
    Query: move list (1.e4 c5), opening name, or anchored fragment (9...Nxd4).
    """
    from chessapp.insights.knowledge.search.retriever import search

    result = search(q.strip(), top_k=top_k)
    return result.to_dict()


@router.post("/positions/brief", response_model=PositionBriefResponse)
def position_brief(body: PositionBriefRequest) -> PositionBriefResponse:
    brief = build_position_brief(
        body.fen.strip(),
        query=body.query,
        include_theory=body.include_theory,
    )
    return PositionBriefResponse(fen=body.fen.strip(), brief=brief)
