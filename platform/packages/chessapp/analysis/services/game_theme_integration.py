"""
Tactical motifs via ChessGrammar POST /extract on engine-flagged positions only.

ChessGrammar is called for blunders and mistakes only — using the position before
the played move (FEN), not a full-game scan.
"""

from __future__ import annotations

import logging
from typing import Any

from chessapp.analysis.core.config import settings
from chessapp.analysis.services.chessgrammar_client import ChessGrammarError, extract_tactics_from_fen

logger = logging.getLogger(__name__)

IMPORTANT_CP_LOSS_THRESHOLD = 125  # mistake floor (inaccuracies excluded)
IMPORTANT_EVAL_SWING_THRESHOLD = 275  # blunder-scale swing only
CHESSGRAMMAR_IMPORTANT_TAGS = frozenset({"blunder", "mistake"})
DEFAULT_MAX_THEMED_MOVES = 12


def _cg_settings() -> dict[str, Any]:
    patterns = settings.chessgrammar_patterns()
    return {
        "base_url": settings.CHESSGRAMMAR_BASE_URL,
        "api_key": settings.CHESSGRAMMAR_API_KEY,
        "depth": settings.CHESSGRAMMAR_DEPTH,
        "with_sequence": settings.CHESSGRAMMAR_WITH_SEQUENCE,
        "patterns": patterns,
    }


def _confidence_from_chessgrammar(tactic: dict[str, Any]) -> float:
    if bool(tactic.get("is_mate")):
        return 0.95
    if bool(tactic.get("gain_confirmed")):
        return 0.88
    gain = int(tactic.get("gain") or 0)
    if gain >= 500:
        return 0.78
    if gain >= 200:
        return 0.58
    if gain >= 100:
        return 0.48
    return 0.42


def _map_chessgrammar_tactic(tactic: dict[str, Any]) -> dict[str, Any] | None:
    motif = str(tactic.get("pattern") or "").strip()
    if not motif:
        return None
    trigger = str(tactic.get("trigger_move") or "").strip()
    seq = tactic.get("sequence")
    pv_line_uci = " ".join(seq) if isinstance(seq, list) and seq else trigger
    gain_confirmed = bool(tactic.get("gain_confirmed"))
    conf = _confidence_from_chessgrammar(tactic)
    min_conf = settings.CHESSGRAMMAR_MIN_CONFIDENCE
    if conf < min_conf and not gain_confirmed and not bool(tactic.get("is_mate")):
        return None
    return {
        "motif": motif,
        "associated_move_uci": trigger,
        "pv_line_uci": pv_line_uci,
        "confidence": round(conf, 4),
        "eval_impact_cp": int(tactic["gain"]) if isinstance(tactic.get("gain"), int) else None,
        "eval_impact_mate_plies": None,
        "engine_confirmed": gain_confirmed,
        "model_agreed": False,
        "model_probability": None,
        "tier": 1 if gain_confirmed or bool(tactic.get("is_mate")) else 2,
        "source": "chessgrammar",
    }


def _map_chessgrammar_tactics(tactics: list[dict[str, Any]]) -> list[dict[str, Any]]:
    mapped: list[dict[str, Any]] = []
    for t in tactics:
        row = _map_chessgrammar_tactic(t)
        if row:
            mapped.append(row)
    mapped.sort(key=lambda d: d.get("confidence", 0), reverse=True)
    return mapped


def load_themes_for_fen(fen: str) -> list[dict[str, Any]]:
    """ChessGrammar POST /extract for a single position."""
    cfg = _cg_settings()
    try:
        logger.info("ChessGrammar POST /extract fen=%s…", fen[:48])
        tactics = extract_tactics_from_fen(
            base_url=cfg["base_url"],
            fen=fen,
            patterns=cfg["patterns"],
            depth=cfg["depth"],
            with_sequence=cfg["with_sequence"],
            api_key=cfg["api_key"],
            timeout_s=25.0,
        )
        return _map_chessgrammar_tactics(tactics)
    except ChessGrammarError as e:
        logger.warning("ChessGrammar /extract failed fen=%s…: %s", fen[:48], e)
        return []


def _is_important_move(
    *,
    tag_type: str | None,
    cp_loss: int | None,
    eval_before: int | None,
    eval_after: int | None,
) -> bool:
    if tag_type in CHESSGRAMMAR_IMPORTANT_TAGS:
        return True
    # Fallback when tags missing: mistake+ cp loss or blunder-scale eval swing only.
    if cp_loss is not None and cp_loss >= IMPORTANT_CP_LOSS_THRESHOLD:
        return True
    if eval_before is not None and eval_after is not None:
        if abs(eval_after - eval_before) >= IMPORTANT_EVAL_SWING_THRESHOLD:
            return True
    return False


