"""
Multi-stage tactical verification: Stockfish multipv → PV sequences → motif detectors → model merge → scored output.
"""
from __future__ import annotations

from chessapp.analysis.core.config import settings
from chessapp.analysis.services.tactical_verification.detectors import detect_across_sequence, material_delta_cp
from chessapp.analysis.services.tactical_verification.multipv_engine import analyze_multipv
from chessapp.analysis.services.tactical_verification.pv_expansion import boards_to_pv_uci_line, expand_pv_to_positions
from chessapp.analysis.services.tactical_verification.scoring import compute_confidence, model_agreed
from chessapp.analysis.services.tactical_verification.types import RawMotifHit, ValidatedMotifResult


def _try_model_probs(fen: str) -> dict[str, float]:
    try:
        from chessapp.analysis.services.theme_inference import get_theme_inference_service

        svc = get_theme_inference_service()
        return svc.predict_probabilities(fen)
    except Exception:
        return {}


def verify_tactics_for_fen(
    fen: str,
    *,
    stockfish_path: str | None = None,
    depth: int | None = None,
    multipv: int | None = None,
    pv_max_plies: int | None = None,
    confidence_threshold: float | None = None,
) -> list[ValidatedMotifResult]:
    """
    Run full pipeline for a single root FEN.

    Returns validated motifs sorted by confidence descending.
    """
    path = stockfish_path or settings.STOCKFISH_PATH
    if not path:
        return []

    depth = depth if depth is not None else settings.TACTICAL_ENGINE_DEPTH
    multipv = multipv if multipv is not None else settings.TACTICAL_MULTIPV
    pv_max = pv_max_plies if pv_max_plies is not None else settings.TACTICAL_PV_MAX_PLIES
    thr = confidence_threshold if confidence_threshold is not None else settings.TACTICAL_CONFIDENCE_THRESHOLD

    lines = analyze_multipv(
        fen,
        stockfish_path=path,
        depth=max(depth, 15),
        multipv=min(multipv, 3),
        pv_max_plies=min(pv_max, 4),
    )
    model_probs = _try_model_probs(fen)

    # (motif, associated_move_uci) -> best result
    best: dict[tuple[str, str], ValidatedMotifResult] = {}

    for line in lines:
        boards = expand_pv_to_positions(fen, line.pv_moves)
        if len(boards) < 2:
            continue
        hits = detect_across_sequence(boards, line.pv_moves)
        pv_uci = boards_to_pv_uci_line(line.pv_moves)

        # Collapse duplicate RawMotifHit same motif same step — keep lowest tier (strongest)
        by_motif_step: dict[tuple[str, int], RawMotifHit] = {}
        for h in hits:
            key = (h.motif, h.step_index)
            cur = by_motif_step.get(key)
            if cur is None or h.tier < cur.tier:
                by_motif_step[key] = h

        for h in by_motif_step.values():
            step = h.step_index
            if step < 0 or step >= len(line.pv_moves):
                continue
            move = line.pv_moves[step]
            assoc_uci = move.uci()
            bprev = boards[step]
            bnext = boards[step + 1]
            eval_cp = material_delta_cp(bprev, bnext)
            mp = model_probs.get(h.motif)
            conf = compute_confidence(tier=h.tier, model_probability=mp)
            if conf < thr:
                continue

            agreed = model_agreed(mp)
            mate_impact = None
            if h.motif == "mate":
                mate_impact = line.mate_plies

            vr = ValidatedMotifResult(
                motif=h.motif,
                associated_move_uci=assoc_uci,
                pv_line_uci=pv_uci,
                confidence=round(conf, 4),
                eval_impact_cp=eval_cp,
                eval_impact_mate_plies=mate_impact,
                engine_confirmed=True,
                model_agreed=agreed,
                model_probability=round(mp, 4) if mp is not None else None,
                tier=h.tier,
            )
            bkey = (h.motif, assoc_uci)
            prev = best.get(bkey)
            if prev is None or vr.confidence > prev.confidence:
                best[bkey] = vr

    out = sorted(best.values(), key=lambda x: x.confidence, reverse=True)
    return out


def verify_tactics_for_fen_as_dicts(
    fen: str,
    **kwargs,
) -> list[dict]:
    """JSON-serializable rows for API layers."""
    rows = verify_tactics_for_fen(fen, **kwargs)
    return [
        {
            "motif": r.motif,
            "associated_move_uci": r.associated_move_uci,
            "pv_line_uci": r.pv_line_uci,
            "confidence": r.confidence,
            "eval_impact_cp": r.eval_impact_cp,
            "eval_impact_mate_plies": r.eval_impact_mate_plies,
            "engine_confirmed": r.engine_confirmed,
            "model_agreed": r.model_agreed,
            "model_probability": r.model_probability,
            "tier": r.tier,
        }
        for r in rows
    ]
