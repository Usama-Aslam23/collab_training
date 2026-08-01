"""Background Stockfish analysis jobs (single worker; parallel games capped)."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field

from sqlalchemy import or_, select

from ..config import analysis_max_parallel
from ..database import SessionLocal
from ..models import ImportedGame
from .game_analysis import ensure_chessapp_analysis

_running: set[tuple[str, int]] = set()
_errors: dict[tuple[str, int], str] = {}


@dataclass
class BatchProgress:
    status: str = "idle"  # idle | running
    total: int = 0
    completed: int = 0
    failed: int = 0
    current_game_ids: list[int] = field(default_factory=list)
    errors: list[dict[str, str | int]] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "status": self.status,
            "total": self.total,
            "completed": self.completed,
            "failed": self.failed,
            "current_game_ids": list(self.current_game_ids),
            "errors": list(self.errors),
        }


_batch: dict[str, BatchProgress] = {}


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


async def run_analysis_job(client_id: str, imported_game_id: int, *, rerun: bool) -> None:
    key = (client_id.strip(), imported_game_id)
    if key in _running:
        return
    _running.add(key)
    _errors.pop(key, None)
    db = SessionLocal()
    try:
        game = db.execute(
            select(ImportedGame).where(
                ImportedGame.id == imported_game_id,
                ImportedGame.client_id == key[0],
            )
        ).scalars().first()
        if game is None:
            _errors[key] = "Game not found"
            return
        await ensure_chessapp_analysis(db, game, rerun=rerun)
        db.commit()
    except Exception as e:
        db.rollback()
        _errors[key] = str(e)
        db2 = SessionLocal()
        try:
            game = db2.get(ImportedGame, imported_game_id)
            if game and game.client_id == key[0]:
                game.analysis_complete = False
                db2.commit()
        finally:
            db2.close()
    finally:
        _running.discard(key)
        db.close()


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
    prog.errors = []

    sem = asyncio.Semaphore(analysis_max_parallel())

    async def worker(gid: int) -> None:
        async with sem:
            prog.current_game_ids.append(gid)
            try:
                await run_analysis_job(cid, gid, rerun=rerun)
                err = get_error(cid, gid)
                if err:
                    prog.failed += 1
                    prog.errors.append({"game_id": gid, "error": err})
                else:
                    prog.completed += 1
            except Exception as e:
                prog.failed += 1
                prog.errors.append({"game_id": gid, "error": str(e)})
            finally:
                if gid in prog.current_game_ids:
                    prog.current_game_ids.remove(gid)

    try:
        await asyncio.gather(*(worker(gid) for gid in ids))
    finally:
        prog.status = "idle"
        prog.current_game_ids = []


def run_batch_analysis_job_sync(
    client_id: str,
    game_ids: list[int],
    *,
    rerun: bool,
) -> None:
    """Sync entrypoint for FastAPI BackgroundTasks (runs full batch to completion)."""
    asyncio.run(run_batch_analysis_job(client_id, game_ids, rerun=rerun))
