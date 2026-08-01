"""DB-backed analysis job queue (v2).

Worker model: claim one pending item at a time (SKIP LOCKED), process via
``analyze_imported_game`` (sync ingest + sync Stockfish). No fan-out of hundreds
of coroutines; no ``running`` rows left scheduled without a live worker thread.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import and_, func, select
from sqlalchemy.orm import Session

from chessapp.games.models import AnalysisJobItemV2, AnalysisJobV2
from chessapp.games.services.game_analysis_pipeline import analyze_imported_game
from chessapp.shared.database import SessionLocal


def _now() -> datetime:
    return datetime.now(timezone.utc)


def create_job(
    db: Session,
    *,
    client_id: str,
    imported_game_ids: list[int],
    concurrency: int = 5,
    rerun: bool = False,
) -> AnalysisJobV2:
    cid = client_id.strip()
    ids = [int(x) for x in imported_game_ids if int(x) > 0]
    ids = list(dict.fromkeys(ids))
    job = AnalysisJobV2(
        client_id=cid,
        status="queued",
        total=len(ids),
        completed=0,
        failed=0,
        concurrency=max(1, min(int(concurrency), 16)),
        rerun=bool(rerun),
    )
    db.add(job)
    db.flush()

    for gid in ids:
        db.add(
            AnalysisJobItemV2(
                job_id=int(job.id),
                imported_game_id=int(gid),
                status="pending",
                attempts=0,
            )
        )
    db.flush()
    return job


def enqueue_imported_games(
    db: Session,
    *,
    client_id: str,
    imported_game_ids: list[int],
    concurrency: int = 5,
    rerun: bool = False,
) -> AnalysisJobV2 | None:
    """Enqueue games on the v2 DB-backed queue (processed by analysis_worker_v2)."""
    ids = [int(x) for x in imported_game_ids if int(x) > 0]
    ids = list(dict.fromkeys(ids))
    if not ids:
        return None
    return create_job(
        db,
        client_id=client_id.strip(),
        imported_game_ids=ids,
        concurrency=concurrency,
        rerun=rerun,
    )


def client_has_active_v2_job(db: Session, *, client_id: str) -> bool:
    return active_job_status(db, client_id=client_id) is not None


def imported_game_in_active_v2_job(
    db: Session,
    *,
    client_id: str,
    imported_game_id: int,
) -> bool:
    """True when this game is pending/running on a queued or active v2 job."""
    cid = client_id.strip()
    gid = int(imported_game_id)
    row = db.execute(
        select(AnalysisJobItemV2.id)
        .join(AnalysisJobV2, AnalysisJobItemV2.job_id == AnalysisJobV2.id)
        .where(
            AnalysisJobV2.client_id == cid,
            AnalysisJobV2.status.in_(("queued", "running")),
            AnalysisJobItemV2.imported_game_id == gid,
            AnalysisJobItemV2.status.in_(("pending", "running")),
        )
        .limit(1)
    ).first()
    return row is not None


def _job_counters_complete(job: AnalysisJobV2) -> bool:
    total = int(job.total or 0)
    if total <= 0:
        return False
    return int(job.completed or 0) + int(job.failed or 0) >= total


def reconcile_job_if_complete(db: Session, *, job_id: int) -> bool:
    """
    When job counters show all games finished but status/items are stale (orphan ``running`` rows),
    mark the job and stray items done so the UI unlocks.
    """
    job = db.get(AnalysisJobV2, int(job_id))
    if job is None or not _job_counters_complete(job):
        return False
    changed = False
    if job.status != "done":
        job.status = "done"
        changed = True
    for item in db.execute(
        select(AnalysisJobItemV2).where(
            AnalysisJobItemV2.job_id == job.id,
            AnalysisJobItemV2.status.in_(("pending", "running")),
        )
    ).scalars():
        item.status = "done"
        item.finished_at = _now()
        changed = True
    if changed:
        job.updated_at = _now()
        db.commit()
    return changed


def active_job_status(db: Session, *, client_id: str) -> dict[str, Any] | None:
    job = db.execute(
        select(AnalysisJobV2)
        .where(
            AnalysisJobV2.client_id == client_id.strip(),
            AnalysisJobV2.status.in_(("queued", "running")),
        )
        .order_by(AnalysisJobV2.id.desc())
        .limit(1)
    ).scalar_one_or_none()
    if job is None:
        return None
    reconcile_job_if_complete(db, job_id=int(job.id))
    job = db.get(AnalysisJobV2, int(job.id))
    if job is None or job.status == "done":
        return None
    return job_status(db, job_id=int(job.id), client_id=client_id)


def job_status(db: Session, *, job_id: int, client_id: str) -> dict[str, Any] | None:
    job = db.execute(
        select(AnalysisJobV2).where(AnalysisJobV2.id == int(job_id), AnalysisJobV2.client_id == client_id.strip())
    ).scalar_one_or_none()
    if job is None:
        return None

    reconcile_job_if_complete(db, job_id=int(job.id))
    db.refresh(job)

    counts = dict(
        db.execute(
            select(AnalysisJobItemV2.status, func.count(AnalysisJobItemV2.id))
            .where(AnalysisJobItemV2.job_id == job.id)
            .group_by(AnalysisJobItemV2.status)
        ).all()
    )
    counts = {str(k): int(v) for k, v in counts.items()}

    sample = list(
        db.execute(
            select(
                AnalysisJobItemV2.imported_game_id,
                AnalysisJobItemV2.status,
                AnalysisJobItemV2.attempts,
                AnalysisJobItemV2.last_error,
            )
            .where(AnalysisJobItemV2.job_id == job.id)
            .order_by(AnalysisJobItemV2.updated_at.desc())
            .limit(10)
        ).all()
    )
    running_game_ids = [
        int(x)
        for x in db.execute(
            select(AnalysisJobItemV2.imported_game_id).where(
                AnalysisJobItemV2.job_id == job.id,
                AnalysisJobItemV2.status == "running",
            )
        ).scalars().all()
    ]

    return {
        "job_id": int(job.id),
        "client_id": job.client_id,
        "status": job.status,
        "concurrency": int(job.concurrency),
        "total": int(job.total),
        "completed": int(job.completed),
        "failed": int(job.failed),
        "running_game_ids": running_game_ids,
        "counts": counts,
        "sample": [
            {
                "imported_game_id": int(gid),
                "status": str(st),
                "attempts": int(at),
                "last_error": (str(err)[:180] if err else None),
            }
            for gid, st, at, err in sample
        ],
    }


def release_stale_running_items(
    db: Session,
    *,
    job_id: int,
    max_running_seconds: float = 120.0,
) -> int:
    """Reset ``running`` items whose worker died (crash / SIGKILL). Called once per job start."""
    job = db.get(AnalysisJobV2, int(job_id))
    if job is None:
        return 0
    cutoff = _now().timestamp() - max_running_seconds
    reset = 0
    for item in db.execute(
        select(AnalysisJobItemV2).where(
            AnalysisJobItemV2.job_id == job.id,
            AnalysisJobItemV2.status == "running",
        )
    ).scalars():
        started = item.started_at
        if started is not None:
            ts = started.timestamp()
            if started.tzinfo is None:
                ts = started.replace(tzinfo=timezone.utc).timestamp()
            if ts > cutoff:
                continue
        item.status = "pending"
        item.started_at = None
        item.heartbeat_at = _now()
        reset += 1
    if reset:
        db.commit()
    return reset


def _claim_next_pending_item(db: Session, *, job_id: int) -> AnalysisJobItemV2 | None:
    stmt = (
        select(AnalysisJobItemV2)
        .where(
            AnalysisJobItemV2.job_id == int(job_id),
            AnalysisJobItemV2.status == "pending",
        )
        .order_by(AnalysisJobItemV2.id.asc())
        .limit(1)
    )
    try:
        stmt = stmt.with_for_update(skip_locked=True)
    except Exception:
        pass
    item = db.execute(stmt).scalar_one_or_none()
    if item is None:
        return None
    item.status = "running"
    item.started_at = _now()
    item.heartbeat_at = _now()
    item.attempts = int(item.attempts or 0) + 1
    db.commit()
    db.refresh(item)
    return item


def claim_next_pending_item(job_id: int) -> int | None:
    """Thread-safe claim: returns item id or None when no pending work."""
    from chessapp.shared.database import SessionLocal

    db = SessionLocal()
    try:
        item = _claim_next_pending_item(db, job_id=int(job_id))
        return int(item.id) if item else None
    finally:
        db.close()


async def run_job_once(
    db: Session,
    *,
    job_id: int,
    client_id: str,
    timeout_s: float = 900.0,
) -> dict[str, Any]:
    job = db.execute(
        select(AnalysisJobV2).where(AnalysisJobV2.id == int(job_id), AnalysisJobV2.client_id == client_id.strip())
    ).scalar_one()
    release_stale_running_items(db, job_id=int(job.id), max_running_seconds=300.0)
    job.status = "running"
    db.commit()

    from chessapp.analysis.core.config import settings as analysis_settings
    from chessapp.analysis.services.stockfish_pool import (
        game_processing_max_parallel,
        stockfish_pool_size,
    )

    pos_parallel = max(1, int(analysis_settings.STOCKFISH_POSITION_MAX_PARALLEL))
    pool_slots = stockfish_pool_size()
    workers = max(1, min(int(job.concurrency), game_processing_max_parallel()))
    workers = max(1, min(workers, pool_slots // pos_parallel))
    print(
        f"[analysis-v2] job={job.id} parallel_games={workers} "
        f"(pool={pool_slots} pos_parallel={pos_parallel})",
        flush=True,
    )
    job_id = int(job.id)
    client_id = job.client_id
    rerun = bool(job.rerun)

    async def _process_item(item_id: int) -> None:
        from chessapp.shared.database import SessionLocal

        work_db = SessionLocal()
        try:
            item = work_db.get(AnalysisJobItemV2, int(item_id))
            if item is None:
                return
            imported_game_id = int(item.imported_game_id)
        finally:
            work_db.close()

        err: str | None = None
        try:
            await asyncio.wait_for(
                analyze_imported_game(client_id, imported_game_id, rerun=rerun),
                timeout=timeout_s,
            )
        except Exception as e:
            err = str(e)[:500]

        work_db = SessionLocal()
        try:
            item = work_db.get(AnalysisJobItemV2, int(item_id))
            job_row = work_db.get(AnalysisJobV2, job_id)
            if item is None or job_row is None:
                return
            item.heartbeat_at = _now()
            item.finished_at = _now()
            if err:
                item.status = "failed"
                item.last_error = err
                job_row.failed += 1
            else:
                item.status = "done"
                item.last_error = None
                job_row.completed += 1
            work_db.commit()
            print(
                f"[analysis-v2] job={job_id} game={imported_game_id} "
                f"{'failed' if err else 'done'} ({job_row.completed}/{job_row.total})",
                flush=True,
            )
        finally:
            work_db.close()

    async def _worker_loop() -> None:
        while True:
            item_id = await asyncio.to_thread(claim_next_pending_item, job_id)
            if item_id is None:
                return
            await _process_item(item_id)

    await asyncio.gather(*(_worker_loop() for _ in range(workers)))

    fin_db = SessionLocal()
    try:
        job_row = fin_db.get(AnalysisJobV2, job_id)
        if job_row is not None:
            remaining = fin_db.execute(
                select(func.count(AnalysisJobItemV2.id)).where(
                    AnalysisJobItemV2.job_id == job_id,
                    AnalysisJobItemV2.status.in_(("pending", "running")),
                )
            ).scalar_one()
            if int(remaining or 0) == 0 or _job_counters_complete(job_row):
                reconcile_job_if_complete(fin_db, job_id=job_id)
            else:
                job_row.status = "running"
                fin_db.commit()
    finally:
        fin_db.close()
    return job_status(db, job_id=job_id, client_id=client_id) or {"job_id": job_id}


# Backwards-compatible aliases for scripts / older callers
def requeue_running_job_items(db: Session, *, job_id: int, client_id: str) -> int:
    del client_id
    job = db.get(AnalysisJobV2, int(job_id))
    if job is None:
        return 0
    n = 0
    for item in db.execute(
        select(AnalysisJobItemV2).where(
            AnalysisJobItemV2.job_id == job.id,
            AnalysisJobItemV2.status == "running",
        )
    ).scalars():
        item.status = "pending"
        item.started_at = None
        item.heartbeat_at = _now()
        n += 1
    if n:
        db.commit()
    return n


def reset_stale_job_items(
    db: Session,
    *,
    job_id: int,
    client_id: str,
    max_running_seconds: float = 120.0,
) -> dict[str, Any]:
    del client_id
    reset = release_stale_running_items(db, job_id=job_id, max_running_seconds=max_running_seconds)
    job = db.get(AnalysisJobV2, int(job_id))
    if job and reset:
        job.status = "queued"
        job.updated_at = _now()
        db.commit()
    return {"ok": True, "reset": reset, "job_id": int(job_id), "status": job.status if job else None}
