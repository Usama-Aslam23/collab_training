from __future__ import annotations

import re

try:
    import chess
except ImportError:  # pragma: no cover
    chess = None  # type: ignore

MOVE_NUMBER_RE = re.compile(r"^\d+\.{1,3}")
SAN_TOKEN_RE = re.compile(
    r"(O-O-O|O-O|[KQRBN]?[a-h]?[1-8]?x?[a-h][1-8](?:=[QRBN])?[+#]?|"
    r"[a-h]x[a-h][1-8](?:=[QRBN])?[+#]?|[a-h][1-8](?:=[QRBN])?[+#]?)",
    re.I,
)
EVAL_SUFFIX_RE = re.compile(
    r"\s*([+−\-=]{1,3}|±|∓|∞|\+\-/=|\+\-/−|\+/−|\+/-)\s*$"
)


def slug_to_moves_san(slug: str) -> str:
    """1.d4_1...Nf6_2.c4 -> 1. d4 1... Nf6 2. c4"""
    parts = slug.replace("_", " ").split()
    out: list[str] = []
    for part in parts:
        m = re.match(r"^(\d+)\.\.\.(.+)$", part)
        if m:
            out.append(f"{m.group(1)}... {m.group(2).strip()}")
            continue
        m = re.match(r"^(\d+)\.(.+)$", part)
        if m:
            out.append(f"{m.group(1)}. {m.group(2).strip()}")
            continue
        out.append(part)
    return " ".join(out)


# Match numbered move chunks like:
#   "5. Bg5" or "5... dxc4" (3 dots) or "5...dxc4" (no space).
MOVE_CHUNK_RE = re.compile(
    r"\d+\.(?:\.\.\.)?\s*(?:O-O-O|O-O|[KQRBN]?[a-h]?[1-8]?x?[a-h][1-8](?:=[QRBN])?[+]?[#]?)",
    re.I,
)


def extract_numbered_move_chunks(text: str, *, max_chunks: int = 80) -> list[str]:
    return [m.group(0) for m in MOVE_CHUNK_RE.finditer(text)][:max_chunks]


def _space_move_numbers(line: str) -> str:
    line = re.sub(r"(\d+\.)(?=[A-Za-z])", r"\1 ", line)
    line = re.sub(r"(\d+\.\.\.)(?=[A-Za-z])", r"\1 ", line)
    return re.sub(r"\s+", " ", line).strip()


def sanitize_move_line(line: str) -> str | None:
    """Validate a move line; strip trailing prose when the line does not parse."""
    line = normalize_move_line(line)
    if not line or len(line) > 200:
        return None

    spaced = _space_move_numbers(line)
    _, _, _, ok = apply_moves_to_board(spaced)
    if ok:
        return spaced

    chunks = extract_numbered_move_chunks(line)
    if not chunks:
        return None
    if len(chunks) == 1:
        rest = line.replace(chunks[0], "", 1).strip()
        if len(rest) > 20:
            return None
    rebuilt = _space_move_numbers(" ".join(chunks))
    _, _, _, ok2 = apply_moves_to_board(rebuilt)
    if ok2:
        return rebuilt
    # Allow continuation-only lines (e.g. "5... dxc4") to be carried forward and merged later.
    if is_continuation_only(rebuilt):
        return rebuilt
    return None


def is_continuation_only(moves_san: str) -> bool:
    text = moves_san.strip()
    if not text:
        return False
    chunks = extract_numbered_move_chunks(text)
    if not chunks:
        return False
    return all("..." in c for c in chunks)


def merge_move_lines(prefix: str, suffix: str) -> str:
    return f"{prefix.rstrip()} {suffix.lstrip()}".strip()


def parent_move_slug(slug: str) -> str | None:
    parts = slug.split("_")
    if len(parts) <= 1:
        return None
    return "_".join(parts[:-1])


def extract_reference_lines_from_prose(prose: str) -> list[str]:
    """Find full move sequences embedded in prose (transpositions, examples)."""
    found: list[str] = []
    for m in re.finditer(
        r"\b(1\.\s+\S+(?:\s+(?:\d+\.(?:\.\.)?\s+\S+)){1,14})",
        prose,
    ):
        cand = sanitize_move_line(m.group(1))
        if cand and cand not in found:
            found.append(cand)
    return found


def normalize_move_line(line: str) -> str:
    line = line.strip()
    line = re.sub(r"\s+", " ", line)
    return line


def extract_san_tokens(text: str) -> list[str]:
    return [m.group(0) for m in SAN_TOKEN_RE.finditer(text)]


def apply_moves_to_board(moves_san: str) -> tuple[str | None, str | None, int, bool]:
    """Return (uci_space_separated, fen, ply_count, ok)."""
    if chess is None:
        return None, None, 0, False

    board = chess.Board()
    tokens = extract_san_tokens(moves_san)
    if not tokens:
        return None, None, 0, False

    applied = 0
    try:
        for token in tokens:
            move = board.parse_san(token)
            board.push(move)
            applied += 1
    except (chess.InvalidMoveError, chess.IllegalMoveError, ValueError):
        uci_partial = " ".join(m.uci() for m in board.move_stack) if board.move_stack else None
        return uci_partial, board.fen() if applied else None, applied, False

    uci = " ".join(m.uci() for m in board.move_stack)
    return uci, board.fen(), applied, True


def strip_eval_from_cell(cell: str) -> tuple[str, str | None]:
    cell = cell.strip()
    match = EVAL_SUFFIX_RE.search(cell)
    if match:
        return cell[: match.start()].strip(), match.group(1)
    return cell, None


def parse_table_row(row: str) -> tuple[str | None, str | None, str | None, str | None] | None:
    """Return (name, moves_san, eval, note) or None."""
    if not row.strip() or "|" not in row:
        return None
    if re.match(r"^\d+\s*\|", row):
        return None

    cells = [c.strip() for c in row.split("|")]
    cells = [c for c in cells if c]
    if len(cells) < 2:
        return None

    name = cells[0]
    if re.match(r"^\d+$", name):
        name = None

    moves_parts: list[str] = []
    eval_sym: str | None = None
    start = 1 if name else 0
    for cell in cells[start:]:
        if re.match(r"^\d+$", cell):
            continue
        body, ev = strip_eval_from_cell(cell)
        if ev and not eval_sym:
            eval_sym = ev
        if body and not re.match(r"^[+\-=±∓∞/]+$", body):
            moves_parts.append(body)

    moves_san = " ".join(moves_parts).strip() or None
    if not name and not moves_san:
        return None

    note = None
    if moves_san and " to " in moves_san.lower():
        note = moves_san

    display_name = name if name and len(name) < 80 else None
    return display_name, moves_san, eval_sym, note
