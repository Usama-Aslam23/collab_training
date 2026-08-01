from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any


@dataclass
class TheoryLine:
    name: str | None
    moves_san: str | None
    eval: str | None = None
    note: str | None = None


@dataclass
class VariationRecord:
    id: str
    source_file: str
    eco_range_raw: str | None
    eco_codes: list[str]
    name: str
    title: str | None
    moves_san: str | None
    moves_uci: str | None
    fen: str | None
    move_count: int
    moves_parse_ok: bool
    prose: str
    lines: list[TheoryLine]
    transpositions: list[str]
    page_type: str  # leaf | hub | index | redirect
    redirect_to: str | None
    exclude_from_rag: bool
    search_text: str
    lichess_name: str | None = None
    lichess_eco: str | None = None
    lichess_pgn: str | None = None

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["lines"] = [asdict(line) for line in self.lines]
        return d
