"""Standalone worker process for the v2 DB-backed analysis queue.

Run alongside the platform API:
  python -m chessapp.games.analysis_worker_v2

Owns Stockfish for batch jobs. The API may still background-analyze interactive
imports; this process never calls ``process_game_background``.
"""

from __future__ import annotations

import asyncio
import fcntl
import signal
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import select

from chessapp.games.models import AnalysisJobV2
from chessapp.games.services.analysis_queue_v2 import release_stale_running_items, run_job_once
from chessapp.analysis.services.stockfish_pool import init_stockfish_pool, shutdown_stockfish_pool
from chessapp.shared.database import SessionLocal, init_db


def _utc() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _claim_next_job(db) -> int | None:
    stmt = (
        select(AnalysisJobV2)
        .where(AnalysisJobV2.status.in_(("queued", "running")))
        .order_by(AnalysisJobV2.created_at.asc(), AnalysisJobV2.id.asc())
    )
    try:
        stmt = stmt.with_for_update(skip_locked=True)
    except Exception:
        pass
    job = db.execute(stmt.limit(1)).scalar_one_or_none()
    if job is None:
        return None
    job.status = "running"
    db.commit()
    return int(job.id)


async def _run_job(job_id: int) -> None:
    db = SessionLocal()
    try:
        job = db.get(AnalysisJobV2, int(job_id))
        if job is None:
            return
        release_stale_running_items(db, job_id=int(job.id), max_running_seconds=120.0)
        await run_job_once(db, job_id=int(job.id), client_id=job.client_id)
    finally:
        db.close()


def _acquire_singleton_lock() -> int | None:
    """Only one worker process per machine (run-dev + manual start used to wedge the queue)."""
    lock_path = Path(__file__).resolve().parents[3] / ".dev-logs" / "analysis-worker-v2.lock"
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    fd = open(lock_path, "w")
    try:
        fcntl.flock(fd.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        print(
            f"[{_utc()}] another v2 analysis worker is already running; exiting",
            flush=True,
        )
        fd.close()
        return None
    return fd


def main(argv: list[str] | None = None) -> int:
    argv = argv or sys.argv[1:]
    lock_fd = _acquire_singleton_lock()
    if lock_fd is None:
        return 0
    poll_s = 2.0
    if argv:
        try:
            poll_s = max(0.5, float(argv[0]))
        except ValueError:
            poll_s = 2.0

    stopping = False

    def _stop(_sig=None, _frame=None) -> None:
        nonlocal stopping
        stopping = True

    signal.signal(signal.SIGINT, _stop)
    signal.signal(signal.SIGTERM, _stop)

    init_db()
    shutdown_stockfish_pool()
    init_stockfish_pool()
    print(f"[{_utc()}] v2 analysis worker started (poll={poll_s}s)", flush=True)
    while not stopping:
        db = SessionLocal()
        try:
            job_id = _claim_next_job(db)
        finally:
            db.close()

        if job_id is None:
            db2 = SessionLocal()
            try:
                for job in db2.execute(
                    select(AnalysisJobV2).where(AnalysisJobV2.status == "running")
                ).scalars():
                    release_stale_running_items(
                        db2, job_id=int(job.id), max_running_seconds=300.0
                    )
            finally:
                db2.close()
            time.sleep(poll_s)
            continue

        print(f"[{_utc()}] claimed job_id={job_id}", flush=True)
        shutdown_stockfish_pool()
        init_stockfish_pool()
        try:
            asyncio.run(_run_job(job_id))
        except Exception as e:
            print(f"[{_utc()}] job_id={job_id} crashed: {e}")
        print(f"[{_utc()}] finished job_id={job_id}", flush=True)

    shutdown_stockfish_pool()
    try:
        fcntl.flock(lock_fd.fileno(), fcntl.LOCK_UN)
        lock_fd.close()
    except Exception:
        pass
    print(f"[{_utc()}] v2 analysis worker stopped")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
