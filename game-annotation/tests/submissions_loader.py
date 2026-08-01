"""Load curated FENs from the position-builder submissions file."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

SUBMISSIONS_PATH = (
    Path(__file__).resolve().parents[1] / "position_builder" / "submissions.jsonl"
)


@dataclass(frozen=True)
class Submission:
    id: str
    fen: str
    side_to_move: str
    labels: tuple[dict[str, Any], ...]
    note: str = ""

    @property
    def label_ids(self) -> list[str]:
        return [lab["id"] for lab in self.labels]


def load_submissions(path: Path | None = None) -> list[Submission]:
    target = path or SUBMISSIONS_PATH
    if not target.is_file():
        raise FileNotFoundError(f"Submissions file not found: {target}")

    out: list[Submission] = []
    for line_no, line in enumerate(target.read_text(encoding="utf-8").splitlines(), start=1):
        line = line.strip()
        if not line:
            continue
        try:
            raw = json.loads(line)
        except json.JSONDecodeError as exc:
            raise ValueError(f"Invalid JSON on line {line_no} of {target}") from exc
        out.append(
            Submission(
                id=str(raw["id"]),
                fen=str(raw["fen"]),
                side_to_move=str(raw["side_to_move"]),
                labels=tuple(raw.get("labels") or ()),
                note=str(raw.get("note") or ""),
            )
        )
    return out
