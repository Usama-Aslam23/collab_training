"""
Stockfish analysis using python-chess. Reuses a process pool when available.

Opening-book data (Lichess explorer) lives in `app.services.opening` and is not invoked
from this module so engine analysis stays on the hot path.
"""
from __future__ import annotations

import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any

import chess
import chess.engine
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from chessapp.analysis.core.config import settings
from chessapp.analysis.models.engine_analysis import EngineAnalysis
from chessapp.analysis.services.stockfish_pool import (
    get_stockfish_pool,
    init_stockfish_pool,
    respawn_engine,
    spawn_stockfish_engine,
    stockfish_position_max_parallel,
)

ANALYSIS_VERSION = "stockfish"
_persist_lock = threading.Lock()


def _analysis_result_from_info(board: chess.Board, info: dict[str, Any], depth: int) -> dict:
    score = info.get("score")
    pv = info.get("pv") or []

    eval_cp: int | None = None
    mate_score: int | None = None
    if score is not None:
        white_score = score.white()
        mate_score = white_score.mate()
        if mate_score is not None:
            eval_cp = None
        else:
            eval_cp = white_score.score()

    best_move_uci: str | None = None
    best_move_san: str | None = None
    if pv:
        best_move = pv[0]
        best_move_uci = best_move.uci()
        try:
            best_move_san = board.san(best_move)
        except ValueError:
            best_move_san = best_move_uci

    principal_variation = " ".join(m.uci() for m in pv) if pv else None
    if principal_variation and len(principal_variation) > 2000:
        principal_variation = principal_variation[:2000]

    return {
        "eval_cp": eval_cp,
        "mate_score": mate_score,
        "best_move_uci": best_move_uci[:20] if best_move_uci else None,
        "best_move_san": best_move_san[:50] if best_move_san else None,
        "principal_variation": principal_variation,
        "depth": depth,
    }


def analyze_fen_with_engine(
    engine: chess.engine.SimpleEngine,
    fen: str,
    depth: int,
) -> dict:
    """Run Stockfish analysis on a FEN using an existing engine instance."""
    board = chess.Board(fen)
    timeout_s = float(getattr(settings, "STOCKFISH_ANALYZE_TIMEOUT_SECONDS", 6.0))
    # python-chess SimpleEngine.analyse() has no `timeout=` kwarg; cap search via Limit.time.
    limit = chess.engine.Limit(depth=depth, time=timeout_s) if timeout_s > 0 else chess.engine.Limit(depth=depth)
    info = engine.analyse(board, limit)
    return _analysis_result_from_info(board, info, depth)


def _analyze_fen_ephemeral(fen: str, depth: int) -> dict:
    path = settings.STOCKFISH_PATH
    if not path:
        raise ValueError("STOCKFISH_PATH is not set")
    engine = spawn_stockfish_engine(path)
    try:
        return analyze_fen_with_engine(engine, fen, depth)
    finally:
        engine.quit()


def analyze_fen(fen: str, depth: int) -> dict:
    """
    Run Stockfish analysis on a FEN position. Returns white-relative evaluation.
    Uses the global engine pool when initialized, otherwise spawns a one-off process.
    """
    try:
        pool = get_stockfish_pool()
    except ValueError:
        return _analyze_fen_ephemeral(fen, depth)
    engine = pool._take()
    try:
        try:
            return analyze_fen_with_engine(engine, fen, depth)
        except Exception:
            # Respawn in-place; never nest acquire() while holding a slot (deadlocks the pool).
            old = engine
            try:
                engine = respawn_engine(old, path=settings.STOCKFISH_PATH)
                pool.replace(old, engine)
            except Exception:
                pass
            return analyze_fen_with_engine(engine, fen, depth)
    finally:
        pool._release(engine)


def analyze_fen_multipv(
    fen: str,
    *,
    depth: int,
    multipv: int = 3,
    pv_max_plies: int = 4,
) -> list[dict[str, Any]]:
    """Run Stockfish multipv on a FEN; returns ranked candidate root moves."""
    from chessapp.analysis.services.tactical_verification.multipv_engine import analyze_multipv

    path = settings.STOCKFISH_PATH
    if not path:
        raise ValueError("STOCKFISH_PATH is not set")
    board = chess.Board(fen)
    lines = analyze_multipv(
        board.fen(),
        stockfish_path=path,
        depth=depth,
        multipv=multipv,
        pv_max_plies=pv_max_plies,
    )
    out: list[dict[str, Any]] = []
    for ln in lines:
        try:
            san = board.san(ln.root_move)
        except ValueError:
            san = ln.root_move.uci()
        out.append(
            {
                "rank": ln.multipv_index,
                "move_uci": ln.root_move.uci(),
                "move_san": san,
                "eval_cp": ln.eval_cp,
                "mate_plies": ln.mate_plies,
            }
        )
    return out


def _existing_analysis(
    session: Session,
    position_id: int,
    depth: int,
) -> EngineAnalysis | None:
    return (
        session.execute(
            select(EngineAnalysis).where(
                EngineAnalysis.position_id == position_id,
                EngineAnalysis.depth == depth,
                EngineAnalysis.analysis_version == ANALYSIS_VERSION,
            )
        )
        .scalars()
        .first()
    )


def _persist_analysis_isolated(position_id: int, depth: int, result: dict) -> bool:
    """
    Insert engine analysis on a fresh session (safe after parallel Stockfish workers).
    Returns True when a new row was written, False when it already existed.
    """
    from chessapp.analysis.db.database import SessionLocal as AnalysisSessionLocal

    db = AnalysisSessionLocal()
    try:
        if _existing_analysis(db, position_id, depth):
            return False
        _persist_analysis(db, position_id, depth, result)
        db.commit()
        return True
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def _persist_analysis(
    session: Session,
    position_id: int,
    depth: int,
    result: dict,
) -> EngineAnalysis:
    from chessapp.shared.sqlite_lock import is_sqlite_database, sqlite_write_lock

    def _write() -> EngineAnalysis:
        existing = _existing_analysis(session, position_id, depth)
        if existing:
            return existing
        analysis = EngineAnalysis(
            position_id=position_id,
            depth=depth,
            eval_cp=result["eval_cp"],
            mate_score=result["mate_score"],
            best_move_uci=result["best_move_uci"],
            best_move_san=result["best_move_san"],
            principal_variation=result["principal_variation"],
            analysis_version=ANALYSIS_VERSION,
        )
        try:
            with session.begin_nested():
                session.add(analysis)
                session.flush()
        except IntegrityError:
            existing = _existing_analysis(session, position_id, depth)
            if existing:
                return existing
            raise
        return analysis

    from chessapp.shared.sqlite_lock import sqlite_retry

    with _persist_lock:
        if is_sqlite_database():

            def _do() -> EngineAnalysis:
                with sqlite_write_lock():
                    return _write()

            return sqlite_retry(_do, session=session)
        return _write()


def analyze_position_if_missing(
    session: Session,
    position_id: int,
    fen_full: str | None,
    fen_key: str,
    depth: int,
) -> tuple[EngineAnalysis, bool]:
    """
    If engine_analysis exists for (position_id, depth, analysis_version), return it and created=False.
    Otherwise run Stockfish, insert a new EngineAnalysis row, and return it with created=True.
    """
    existing = _existing_analysis(session, position_id, depth)
    if existing:
        return existing, False

    fen = fen_full if fen_full else fen_key
    result = analyze_fen(fen, depth)
    analysis = _persist_analysis(session, position_id, depth, result)
    return analysis, True


def analyze_positions_parallel(
    session: Session,
    items: list[tuple[int, str | None, str]],
    depth: int,
    *,
    max_workers: int | None = None,
) -> tuple[int, int]:
    """
    Analyze many positions, reusing the Stockfish pool with up to max_workers threads.
    Each item is (position_id, fen_full, fen_key). Returns (created_count, skipped_count).
    """
    if not items:
        return 0, 0

    init_stockfish_pool()
    workers = max_workers if max_workers is not None else stockfish_position_max_parallel()
    workers = max(1, min(workers, len(items)))

    pending: list[tuple[int, str]] = []
    skipped = 0
    for position_id, fen_full, fen_key in items:
        if _existing_analysis(session, position_id, depth):
            skipped += 1
            continue
        pending.append((position_id, fen_full if fen_full else fen_key))

    if not pending:
        return 0, skipped

    def _worker(item: tuple[int, str]) -> tuple[int, dict]:
        position_id, fen = item
        result = analyze_fen(fen, depth)
        return position_id, result

    created = 0
    with ThreadPoolExecutor(max_workers=workers) as executor:
        futures = {executor.submit(_worker, item): item for item in pending}
        for future in as_completed(futures):
            position_id, result = future.result()
            if _persist_analysis_isolated(position_id, depth, result):
                created += 1
            else:
                skipped += 1

    return created, skipped
