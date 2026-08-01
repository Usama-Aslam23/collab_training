"""Legacy `/api/profile/intelligence/*` paths."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from chessapp.insights.intelligence_report import build_intelligence_report
from chessapp.insights.router import IntelligenceReportResponse
from chessapp.shared.database import get_db

router = APIRouter(prefix="/api/profile/intelligence", tags=["legacy-intelligence"])


@router.get("/report", response_model=IntelligenceReportResponse)
def report_legacy(
    client_id: str = Query(...),
    limit: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
) -> IntelligenceReportResponse:
    return IntelligenceReportResponse(report=build_intelligence_report(db, client_id, limit=limit))


@router.post("/rebuild-snapshots")
def rebuild_legacy(client_id: str = Query(...), db: Session = Depends(get_db)) -> dict:
    from chessapp.insights.router import rebuild_snapshots

    return rebuild_snapshots(client_id=client_id, db=db)
