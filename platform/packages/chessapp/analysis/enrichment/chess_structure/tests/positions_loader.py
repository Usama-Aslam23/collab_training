"""Load structure and feature expectations from tests/positions.txt."""

from __future__ import annotations

import ast
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

POSITIONS_FILE = Path(__file__).resolve().parent / "positions.txt"

# User labels in positions.txt -> classifier ids in catalog.py
STRUCTURE_LABEL_TO_ID: dict[str, str] = {
    "carlsbad": "carlsbad",
    "queenside_minority": "carlsbad",  # plan checked via carlsbad hit
    "hanging_pawns": "hanging_pawns",
    "IQP": "isolani",
    "Rauzer": "rauzer_formation",
    "Boleslavsky_wall": "open_kid",
    "Scheveningen": "scheveningen",
    "dragon": "dragon",
    "Maróczy": "maroczy",
    "Maroczy": "maroczy",
    "hedgehog": "hedgehog",
    "Boleslavsky_hole": "najdorf_type_i",
    "d5-chain": "kid_complex",
    "e5-chain": "e5_chain",
    "panov": "panov",
    "stonewall": "stonewall",
    "slav": "slav_formation",
    "caro": "caro_kann_formation",
}

_LINE_RE = re.compile(r'^"([^"]+)",\s*(.+),\s*"([^"]*)"\s*$')


@dataclass(frozen=True)
class PositionCase:
    """One row from positions.txt."""

    line_no: int
    fen: str
    side: str  # "W", "B", or ""
    structure_labels: tuple[str, ...]
    structure_ids: frozenset[str]
    feature_checks: tuple[dict[str, Any], ...]
    label: str = ""

    @property
    def expects_structure(self) -> bool:
        return bool(self.structure_ids)


def _parse_expectations(raw: list[Any]) -> tuple[tuple[str, ...], frozenset[str], tuple[dict[str, Any], ...]]:
    labels: list[str] = []
    ids: set[str] = set()
    features: list[dict[str, Any]] = []

    for item in raw:
        if isinstance(item, str):
            labels.append(item)
            cid = STRUCTURE_LABEL_TO_ID.get(item)
            if cid:
                ids.add(cid)
        elif isinstance(item, dict):
            features.append(item)

    return tuple(labels), frozenset(ids), tuple(features)


def load_position_cases(path: Path | None = None) -> list[PositionCase]:
    path = path or POSITIONS_FILE
    cases: list[PositionCase] = []
    for line_no, line in enumerate(path.read_text().splitlines(), start=1):
        line = line.strip()
        if not line or line.startswith("positions,"):
            continue
        m = _LINE_RE.match(line)
        if not m:
            raise ValueError(f"positions.txt:{line_no}: cannot parse line: {line!r}")
        fen, expect_str, side = m.group(1), m.group(2), m.group(3).strip()
        raw = ast.literal_eval(expect_str)
        if not isinstance(raw, list):
            raw = [raw]
        labels, ids, features = _parse_expectations(raw)
        label = labels[0] if labels else (f"features_{line_no}" if features else f"line_{line_no}")
        cases.append(
            PositionCase(
                line_no=line_no,
                fen=fen,
                side=side,
                structure_labels=labels,
                structure_ids=ids,
                feature_checks=features,
                label=label,
            )
        )
    return cases


def structure_cases() -> list[PositionCase]:
    return [c for c in load_position_cases() if c.expects_structure]


def feature_cases() -> list[PositionCase]:
    return [c for c in load_position_cases() if c.feature_checks]
