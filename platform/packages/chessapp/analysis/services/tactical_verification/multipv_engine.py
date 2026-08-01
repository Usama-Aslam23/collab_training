"""
Stockfish multipv analysis: source of truth for candidate PV lines.
"""
from __future__ import annotations

import chess
import chess.engine

from chessapp.analysis.services.tactical_verification.types import MultipvLine


def _white_eval_from_pov_score(score: chess.engine.PovScore | None) -> tuple[int | None, int | None]:
    """Return (eval_cp, mate_plies) from white's perspective; mate_plies signed."""
    if score is None:
        return None, None
    w = score.white()
    m = w.mate()
    if m is not None:
        return None, m
    return w.score(), None


def _analyze_multipv_with_engine(
    board: chess.Board,
    engine: chess.engine.SimpleEngine,
    *,
    depth: int,
    multipv: int,
    pv_max_plies: int,
) -> list[MultipvLine]:
    infos = engine.analyse(
        board,
        chess.engine.Limit(depth=max(depth, 15)),
        multipv=multipv,
    )
    if not isinstance(infos, list):
        infos = [infos]

    lines: list[MultipvLine] = []
    for idx, info in enumerate(infos[:multipv]):
        pv = list(info.get("pv") or [])
        if not pv:
            continue
        root_move = pv[0]
        tail = pv[1 : max(0, pv_max_plies - 1)]
        pv_moves = [root_move] + tail
        eval_cp, mate_plies = _white_eval_from_pov_score(info.get("score"))
        lines.append(
            MultipvLine(
                multipv_index=idx + 1,
                root_move=root_move,
                eval_cp=eval_cp,
                mate_plies=mate_plies,
                pv_moves=pv_moves,
            )
        )
    return lines


def analyze_multipv(
    fen: str,
    *,
    stockfish_path: str,
    depth: int = 15,
    multipv: int = 3,
    pv_max_plies: int = 4,
) -> list[MultipvLine]:
    """
    Run Stockfish with multipv and fixed depth. Returns up to `multipv` lines with
    root move and PV continuation truncated to pv_max_plies total moves (including root).
    """
    board = chess.Board(fen)
    try:
        from chessapp.analysis.services.stockfish_pool import get_stockfish_pool

        with get_stockfish_pool().acquire() as engine:
            return _analyze_multipv_with_engine(
                board, engine, depth=depth, multipv=multipv, pv_max_plies=pv_max_plies
            )
    except ValueError:
        pass

    from chessapp.analysis.services.stockfish_pool import spawn_stockfish_engine

    engine = spawn_stockfish_engine(stockfish_path)
    try:
        return _analyze_multipv_with_engine(
            board, engine, depth=depth, multipv=multipv, pv_max_plies=pv_max_plies
        )
    finally:
        engine.quit()
