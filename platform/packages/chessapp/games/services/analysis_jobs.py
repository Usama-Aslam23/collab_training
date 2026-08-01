"""Background Stockfish analysis jobs (single worker; parallel games capped)."""

from __future__ import annotations

import asyncio
import threading
from dataclasses import dataclass, field

from chessapp.games.config_legacy import analysis_max_parallel
from chessapp.games.services.game_analysis import ensure_chessapp_analysis_by_id

_running: set[tuple[str, int]] = set()
_errors: dict[tuple[str, int], str] = {}


@dataclass
class BatchProgress:
    status: str = "idle"  # idle | running
    total: int = 0
    completed: int = 0
    failed: int = 0
    current_game_ids: list[int] = field(default_factory=list)
    current_run_ids: list[int] = field(default_factory=list)
    errors: list[dict[str, str | int]] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "status": self.status,
            "total": self.total,
            "completed": self.completed,
            "failed": self.failed,
            "current_game_ids": list(self.current_game_ids),
            "current_run_ids": list(self.current_run_ids),
            "errors": list(self.errors),
        }


_batch: dict[str, BatchProgress] = {}
_batch_threads: dict[str, threading.Thread] = {}
_batch_lock = threading.Lock()
_batch_cancel: dict[str, threading.Event] = {}


def is_running(client_id: str, imported_game_id: int) -> bool:
    return (client_id.strip(), imported_game_id) in _running


def get_error(client_id: str, imported_game_id: int) -> str | None:
    return _errors.get((client_id.strip(), imported_game_id))


def clear_error(client_id: str, imported_game_id: int) -> None:
    _errors.pop((client_id.strip(), imported_game_id), None)


def batch_progress(client_id: str) -> BatchProgress:
    cid = client_id.strip()
    if cid not in _batch:
        _batch[cid] = BatchProgress()
    return _batch[cid]


def is_batch_running(client_id: str) -> bool:
    return batch_progress(client_id).status == "running"


def start_analysis_job_background(client_id: str, imported_game_id: int, *, rerun: bool) -> None:
    """
    Run run_analysis_job in a dedicated thread so it never ties up the server worker pool.
    Safe to call multiple times; the in-memory _running guard de-dupes.
    """

    cid = client_id.strip()
    gid = int(imported_game_id)

    def _run() -> None:
        asyncio.run(run_analysis_job(cid, gid, rerun=rerun))

    t = threading.Thread(target=_run, name=f"analysis-job-{cid[:6]}-{gid}", daemon=True)
    t.start()


def start_batch_analysis_job_background(client_id: str, game_ids: list[int], *, rerun: bool) -> None:
    """
    Start a batch run in a dedicated thread per client_id.
    Avoids starving FastAPI sync endpoints (which run in a threadpool).
    """
    cid = client_id.strip()
    with _batch_lock:
        existing = _batch_threads.get(cid)
        if existing is not None and existing.is_alive():
            return

        def _run() -> None:
            asyncio.run(run_batch_analysis_job(cid, game_ids, rerun=rerun))

        t = threading.Thread(target=_run, name=f"batch-analysis-{cid[:6]}", daemon=True)
        _batch_threads[cid] = t
        t.start()


async def run_analysis_job(client_id: str, imported_game_id: int, *, rerun: bool) -> None:
    key = (client_id.strip(), imported_game_id)
    if key in _running:
        return
    _running.add(key)
    _errors.pop(key, None)
    try:
        await ensure_chessapp_analysis_by_id(key[0], imported_game_id, rerun=rerun)
    except Exception as e:
        _errors[key] = str(e)
        from chessapp.shared.database import SessionLocal
        from chessapp.games.models import ImportedGame

        db = SessionLocal()
        try:
            game = db.get(ImportedGame, imported_game_id)
            if game and game.client_id == key[0]:
                game.analysis_complete = False
                try:
                    from chessapp.analysis.models.analysis_run import AnalysisRun

                    if game.analysis_run_id:
                        run = db.get(AnalysisRun, int(game.analysis_run_id))
                        if run:
                            run.status = "failed"
                            run.error = str(e)[:500]
                except Exception:
                    pass
                db.commit()
        finally:
            db.close()
    finally:
        _running.discard(key)


async def run_batch_analysis_job(
    client_id: str,
    game_ids: list[int],
    *,
    rerun: bool,
) -> None:
    cid = client_id.strip()
    prog = batch_progress(cid)
    if prog.status == "running":
        return

    ids = list(dict.fromkeys(game_ids))
    if not ids:
        return

    prog.status = "running"
    prog.total = len(ids)
    prog.completed = 0
    prog.failed = 0
    prog.current_game_ids = []
    prog.current_run_ids = []
    prog.errors = []

    from chessapp.shared.database import SessionLocal
    from chessapp.games.services.analysis_run_service import prime_batch_runs

    db = SessionLocal()
    run_by_game: dict[int, int] = {}
    try:
        run_by_game = prime_batch_runs(db, cid, ids, rerun=rerun)
        db.commit()
    finally:
        db.close()
    prog.current_run_ids = list(run_by_game.values())

    sem = asyncio.Semaphore(analysis_max_parallel())

    async def worker(gid: int) -> None:
        if _batch_cancel.get(cid) is not None and _batch_cancel[cid].is_set():
            return
        async with sem:
            if _batch_cancel.get(cid) is not None and _batch_cancel[cid].is_set():
                return
            prog.current_game_ids.append(gid)
            run_id = run_by_game.get(gid)
            try:
                await run_analysis_job(cid, gid, rerun=rerun)
                err = get_error(cid, gid)
                if err:
                    prog.failed += 1
                    err_row: dict[str, str | int] = {"game_id": gid, "error": err}
                    if run_id:
                        err_row["run_id"] = run_id
                    prog.errors.append(err_row)
                else:
                    prog.completed += 1
            except Exception as e:
                prog.failed += 1
                err_row = {"game_id": gid, "error": str(e)}
                if run_id:
                    err_row["run_id"] = run_id
                prog.errors.append(err_row)
            finally:
                if gid in prog.current_game_ids:
                    prog.current_game_ids.remove(gid)
                if run_id and run_id in prog.current_run_ids:
                    prog.current_run_ids.remove(run_id)

    try:
        await asyncio.gather(*(worker(gid) for gid in ids))
    finally:
        prog.status = "idle"
        prog.current_game_ids = []
        evt = _batch_cancel.get(cid)
        if evt is not None:
            evt.clear()


def cancel_and_reset_batch(client_id: str) -> None:
    """
    Best-effort cancel/reset for a client's batch progress.
    Stops scheduling new games; in-flight games may continue but will clear _running on completion.
    """
    cid = client_id.strip()
    with _batch_lock:
        if cid not in _batch_cancel:
            _batch_cancel[cid] = threading.Event()
        _batch_cancel[cid].set()
        prog = batch_progress(cid)
        prog.status = "idle"
        prog.total = 0
        prog.completed = 0
        prog.failed = 0
        prog.current_game_ids = []
        prog.current_run_ids = []
        prog.errors = []
        # Clear in-memory running/error flags for this client (safe even if work continues).
        for key in list(_errors.keys()):
            if key[0] == cid:
                _errors.pop(key, None)
        for key in list(_running):
            if key[0] == cid:
                _running.discard(key)


def run_batch_analysis_job_sync(
    client_id: str,
    game_ids: list[int],
    *,
    rerun: bool,
) -> None:
    """Sync entrypoint for FastAPI BackgroundTasks (runs full batch to completion)."""
    asyncio.run(run_batch_analysis_job(client_id, game_ids, rerun=rerun))
