from __future__ import annotations

import csv
import io
import re
import urllib.request
from dataclasses import dataclass
from pathlib import Path

try:
    import chess
except ImportError:  # pragma: no cover
    chess = None  # type: ignore

LICHESS_RAW_URL = "https://raw.githubusercontent.com/lichess-org/chess-openings/master/{letter}.tsv"
DEFAULT_CACHE_DIR = Path(__file__).resolve().parents[1] / "vendor" / "lichess-openings"


@dataclass(frozen=True)
class LichessOpening:
    eco: str
    name: str
    pgn: str
    uci: str
    epd: str | None


def pgn_to_uci_epd(pgn: str) -> tuple[str, str | None]:
    if chess is None:
        return "", None
    board = chess.Board()
    uci_moves: list[str] = []
    for token in re.findall(
        r"O-O-O|O-O|[KQRBN]?[a-h]?[1-8]?x?[a-h][1-8](?:=[QRBN])?[+#]?|"
        r"[a-h]x[a-h][1-8](?:=[QRBN])?[+#]?|[a-h][1-8](?:=[QRBN])?[+#]?",
        pgn,
        flags=re.I,
    ):
        try:
            move = board.parse_san(token)
        except (chess.InvalidMoveError, chess.IllegalMoveError, ValueError):
            break
        board.push(move)
        uci_moves.append(move.uci())
    epd = board.epd() if uci_moves else None
    return " ".join(uci_moves), epd


def _normalize_tsv_text(text: str) -> str:
    """Drop markdown/preamble lines; keep from the eco,name,pgn header."""
    lines = text.splitlines()
    for i, line in enumerate(lines):
        if line.strip().lower().startswith("eco\t"):
            return "\n".join(lines[i:])
    return text


def load_tsv_text(text: str) -> list[LichessOpening]:
    rows: list[LichessOpening] = []
    text = _normalize_tsv_text(text)
    reader = csv.DictReader(io.StringIO(text), delimiter="\t")
    for row in reader:
        eco = (row.get("eco") or "").strip().upper()
        name = (row.get("name") or "").strip()
        pgn = (row.get("pgn") or "").strip()
        if not eco or not name or not pgn:
            continue
        uci = (row.get("uci") or "").strip()
        epd = (row.get("epd") or "").strip() or None
        if not uci:
            uci, epd_computed = pgn_to_uci_epd(pgn)
            if epd is None:
                epd = epd_computed
        rows.append(LichessOpening(eco=eco, name=name, pgn=pgn, uci=uci, epd=epd))
    return rows


def download_lichess_tsvs(cache_dir: Path | None = None) -> Path:
    cache_dir = cache_dir or DEFAULT_CACHE_DIR
    cache_dir.mkdir(parents=True, exist_ok=True)
    for letter in "abcde":
        dest = cache_dir / f"{letter}.tsv"
        if dest.is_file() and dest.stat().st_size > 0:
            continue
        url = LICHESS_RAW_URL.format(letter=letter)
        with urllib.request.urlopen(url, timeout=60) as resp:
            dest.write_bytes(resp.read())
    return cache_dir


def load_lichess_openings(
    *,
    cache_dir: Path | None = None,
    download: bool = True,
) -> list[LichessOpening]:
    cache_dir = cache_dir or DEFAULT_CACHE_DIR
    if download:
        try:
            download_lichess_tsvs(cache_dir)
        except OSError:
            pass

    openings: list[LichessOpening] = []
    for letter in "abcde":
        path = cache_dir / f"{letter}.tsv"
        if not path.is_file():
            continue
        openings.extend(load_tsv_text(path.read_text(encoding="utf-8")))
    return openings


class LichessIndex:
    """Longest-prefix UCI match (Lichess classification style)."""

    def __init__(self, openings: list[LichessOpening]) -> None:
        self._by_uci: dict[str, LichessOpening] = {}
        for row in openings:
            if row.uci and row.uci not in self._by_uci:
                self._by_uci[row.uci] = row

    def __len__(self) -> int:
        return len(self._by_uci)

    def get_by_uci(self, uci: str | None) -> LichessOpening | None:
        """Exact UCI key lookup (stable catalog identity for a named line)."""
        if not uci:
            return None
        return self._by_uci.get(uci.strip())

    def match_longest_prefix(self, uci: str | None) -> LichessOpening | None:
        if not uci:
            return None
        tokens = uci.split()
        best: LichessOpening | None = None
        for n in range(len(tokens), 0, -1):
            prefix = " ".join(tokens[:n])
            hit = self._by_uci.get(prefix)
            if hit:
                best = hit
                break
        return best
