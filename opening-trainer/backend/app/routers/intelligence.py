from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import ImportedGame
from ..schemas import IntelligenceReportResponse, IntelligenceRebuildResponse
from ..services.game_analysis import refresh_intelligence_snapshot
from ..services.intelligence_report import build_intelligence_report

router = APIRouter(prefix="/api/profile/intelligence", tags=["intelligence"])


@router.get("/report", response_model=IntelligenceReportResponse)
def intelligence_report(
    client_id: str,
    limit: int = 20,
    db: Session = Depends(get_db),
) -> IntelligenceReportResponse:
    if not client_id.strip():
        raise HTTPException(status_code=400, detail="client_id required")
    limit = max(1, min(limit, 50))
    data = build_intelligence_report(db, client_id.strip(), limit=limit)
    return IntelligenceReportResponse(**data)


@router.post("/rebuild-snapshots", response_model=IntelligenceRebuildResponse)
async def rebuild_snapshots(
    client_id: str,
    limit: int = 30,
    db: Session = Depends(get_db),
) -> IntelligenceRebuildResponse:
    if not client_id.strip():
        raise HTTPException(status_code=400, detail="client_id required")
    cid = client_id.strip()
    limit = max(1, min(limit, 100))
    games = list(
        db.execute(
            select(ImportedGame)
            .where(
                ImportedGame.client_id == cid,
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
    for game in games:
        try:
            await refresh_intelligence_snapshot(db, game)
            rebuilt += 1
        except Exception:
            failed += 1
    db.commit()
    return IntelligenceRebuildResponse(
        status="ok",
        rebuilt=rebuilt,
        failed=failed,
        message=f"Rebuilt {rebuilt} snapshot(s)" + (f", {failed} failed" if failed else ""),
    )
