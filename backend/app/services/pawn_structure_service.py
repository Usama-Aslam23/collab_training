"""FEN pawn-structure classification + structure theory excerpts."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

_REPO_ROOT = Path(__file__).resolve().parents[3]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from chess_structure.coach_payload import build_pawn_structure_payload  # noqa: E402


def analyze_pawn_structure(fen: str, **kwargs: Any) -> dict[str, Any]:
    return build_pawn_structure_payload(fen.strip(), **kwargs)
