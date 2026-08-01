from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from chessapp.games.models import ImportedGame
from chessapp.games.services.analysis_queue_v2 import (
    active_job_status,
    create_job,
    job_status,
    reset_stale_job_items,
    run_job_once,
)
from chessapp.shared.database import get_db

router = APIRouter(prefix="/api/v2/analysis", tags=["analysis-v2"])


class EnqueueRequest(BaseModel):
    game_ids: list[int] | None = None
    limit: int = Field(20, ge=1, le=500)
    concurrency: int = Field(5, ge=1, le=16)
    only_unanalyzed: bool = True
    rerun: bool = False


@router.post("/enqueue")
async def enqueue_analysis(
    body: EnqueueRequest,
    client_id: str = Query(...),
    db: Session = Depends(get_db),
) -> dict:
    cid = client_id.strip()
    if body.game_ids:
        ids = [int(x) for x in body.game_ids]
        if body.only_unanalyzed and not body.rerun:
            ids = list(
                db.execute(
                    select(ImportedGame.id).where(
                        ImportedGame.client_id == cid,
                        ImportedGame.id.in_(ids),
                        ImportedGame.analysis_complete.is_(False),
                    )
                ).scalars().all()
            )
    else:
        stmt = select(ImportedGame.id).where(ImportedGame.client_id == cid)
        if body.only_unanalyzed:
            stmt = stmt.where(ImportedGame.analysis_complete.is_(False))
        ids = list(
            db.execute(
                stmt.order_by(ImportedGame.played_at.desc().nullslast(), ImportedGame.created_at.desc()).limit(
                    int(body.limit)
                )
            ).scalars().all()
        )
    if not ids:
        return {"ok": True, "queued": 0, "job_id": None}
    job = create_job(
        db,
        client_id=cid,
        imported_game_ids=ids,
        concurrency=int(body.concurrency),
        rerun=bool(body.rerun),
    )
    db.commit()
    n = int(job.concurrency)
    return {
        "ok": True,
        "queued": int(job.total),
        "job_id": int(job.id),
        "message": f"Queued {int(job.total)} game(s); worker runs {n} at a time until done.",
    }


@router.get("/active")
def get_active_job(client_id: str = Query(...), db: Session = Depends(get_db)) -> dict:
    st = active_job_status(db, client_id=client_id)
    if st is None:
        return {"job_id": None}
    return st


@router.get("/jobs/{job_id}")
def get_job(job_id: int, client_id: str = Query(...), db: Session = Depends(get_db)) -> dict:
    st = job_status(db, job_id=int(job_id), client_id=client_id)
    if st is None:
        raise HTTPException(status_code=404, detail="Job not found")
    return st


@router.post("/jobs/{job_id}/reset-stale")
def reset_stale_items(
    job_id: int,
    client_id: str = Query(...),
    max_running_seconds: float = Query(120, ge=30, le=3600),
    db: Session = Depends(get_db),
) -> dict:
    """Re-queue job items stuck in running (e.g. after API reload or hung Stockfish)."""
    st = job_status(db, job_id=int(job_id), client_id=client_id)
    if st is None:
        raise HTTPException(status_code=404, detail="Job not found")
    return reset_stale_job_items(
        db,
        job_id=int(job_id),
        client_id=client_id,
        max_running_seconds=float(max_running_seconds),
    )


@router.post("/jobs/{job_id}/run-once")
async def run_job_inline(
    job_id: int,
    client_id: str = Query(...),
    db: Session = Depends(get_db),
) -> dict:
    """
    Dev-only helper: run a queued job to completion in this API process.
    (In production you'll run a separate worker process.)
    """
    st = job_status(db, job_id=int(job_id), client_id=client_id)
    if st is None:
        raise HTTPException(status_code=404, detail="Job not found")
    return await run_job_once(db, job_id=int(job_id), client_id=client_id)

