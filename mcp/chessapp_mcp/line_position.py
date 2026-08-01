"""Parse move lists to grounded FEN for coach / MCP tools."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

_OPENING_THEORY = Path(__file__).resolve().parents[2] / "opening-theory"
if _OPENING_THEORY.is_dir() and str(_OPENING_THEORY) not in sys.path:
    sys.path.insert(0, str(_OPENING_THEORY))

from search.position import position_from_moves_text  # noqa: E402

COACH_SCRATCH_LINE_ID = "coach-parsed-position"


def parse_line_position_json(
    moves_text: str,
    *,
    starting_fen: str | None = None,
    title: str | None = None,
) -> str:
    pos = position_from_moves_text(moves_text, starting_fen=starting_fen)
    if not pos.get("ok"):
        return json.dumps(pos, indent=2)
    pos["board_attachment"] = {
        "mode": "line",
        "line_id": COACH_SCRATCH_LINE_ID,
        "title": title or "Coach position",
        "starting_fen": "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1",
        "moves_san": pos["moves_applied_san"],
        "side": pos["side_to_move"],
        "interactive": True,
        "played_count": len(pos["moves_applied_san"]),
        "current_fen": pos["fen"],
    }
    pos["usage"] = (
        "Use position.fen, side_to_move, and coaching_hint for recommendations. "
        "Prefer verify_opening_move(moves_text=..., move_san=...) over passing fen alone."
    )
    return json.dumps(pos, indent=2, ensure_ascii=False)
