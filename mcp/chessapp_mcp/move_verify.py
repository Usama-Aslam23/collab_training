"""Verify coach-suggested moves: repertoire → theory → book → Stockfish."""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Any

import chess

from .client import AnalyzerClient, TrainerClient

_OPENING_THEORY = Path(__file__).resolve().parents[2] / "opening-theory"
if _OPENING_THEORY.is_dir() and str(_OPENING_THEORY) not in sys.path:
    sys.path.insert(0, str(_OPENING_THEORY))

from parser.moves import extract_san_tokens  # noqa: E402
from search.position import position_from_moves_text  # noqa: E402

BOOK_MIN_POPULARITY = 0.012
ENGINE_TOP_N = 3
ENGINE_MAX_CP_LOSS = 55
DEFAULT_ENGINE_DEPTH = 14

SAN_TOKEN_RE = re.compile(
    r"(O-O-O|O-O|[KQRBN]?[a-h]?[1-8]?x?[a-h][1-8](?:=[QRBN])?[+#]?|"
    r"[a-h]x[a-h][1-8](?:=[QRBN])?[+#]?|[a-h][1-8](?:=[QRBN])?[+#]?)",
    re.I,
)


def fen_key(fen: str | None) -> str | None:
    if not fen:
        return None
    parts = fen.split()
    if len(parts) < 4:
        return None
    return " ".join(parts[:4])


def normalize_san(san: str) -> str:
    s = san.strip()
    if s.endswith("++"):
        s = s[:-1]
    return s.rstrip("?!. ")


def sans_equal(a: str, b: str) -> bool:
    na, nb = normalize_san(a), normalize_san(b)
    if na == nb:
        return True
    try:
        board = chess.Board()
        ma = board.parse_san(na)
        board.push(ma)
        mb = board.parse_san(nb)
        return ma == mb
    except ValueError:
        return False


def _side_label(board: chess.Board) -> str:
    return "White" if board.turn == chess.WHITE else "Black"


def resolve_fen_for_verify(
    fen: str | None,
    moves_text: str | None,
) -> tuple[str | None, dict[str, Any] | None, str | None]:
    """Prefer parsing moves_text so the agent cannot pass a hallucinated FEN."""
    if moves_text and moves_text.strip():
        pos = position_from_moves_text(moves_text.strip())
        if not pos.get("ok"):
            return None, pos, pos.get("error") or "could not parse moves_text"
        parsed_fen = pos["fen"]
        if fen and fen.strip():
            pfk = fen_key(parsed_fen)
            if pfk and fen_key(fen.strip()) != pfk:
                pos["fen_warning"] = (
                    "Ignored provided fen; used FEN from moves_text because they did not match."
                )
        return parsed_fen, pos, None
    if fen and fen.strip():
        return fen.strip(), None, None
    return None, None, "fen or moves_text is required"


def check_legal(fen: str, move_san: str) -> tuple[bool, str | None, str | None]:
    try:
        board = chess.Board(fen)
    except ValueError as e:
        return False, None, f"invalid FEN: {e}"
    stm = _side_label(board)
    try:
        move = board.parse_san(move_san.strip())
    except ValueError as e:
        return False, None, f"cannot parse {move_san!r} as a {stm} move: {e}"
    if move not in board.legal_moves:
        return (
            False,
            None,
            f"{move_san!r} is not legal — it is {stm}'s turn in the given position",
        )
    played = board.san(move)
    board.push(move)
    return True, played, None


def move_in_theory_texts(fen: str, move_san: str, theory_texts: list[str]) -> bool:
    fk = fen_key(fen)
    if not fk or not theory_texts:
        return False
    for text in theory_texts:
        if not text or not text.strip():
            continue
        board = chess.Board()
        for san in extract_san_tokens(text):
            if fen_key(board.fen()) == fk:
                if sans_equal(san, move_san):
                    return True
                return False
            try:
                board.push_san(san)
            except ValueError:
                break
    return False


async def check_repertoire(
    trainer: TrainerClient,
    *,
    line_id: str,
    fen: str,
    move_san: str,
    played_san: list[str] | None,
) -> bool:
    played = played_san or []
    try:
        state = await trainer.get_json(
            "POST",
            "/api/opening/state",
            json_body={"line_id": line_id, "played_san": played, "mode": "learn"},
        )
    except Exception:
        return False
    if not isinstance(state, dict) or not state.get("valid"):
        return False
    if fen_key(state.get("fen")) == fen_key(fen) and state.get("user_to_move"):
        acceptable = state.get("acceptable_moves") or []
        if any(sans_equal(m, move_san) for m in acceptable):
            return True
    try:
        line = await trainer.get_json("GET", f"/api/lines/{line_id}")
    except Exception:
        return False
    if not isinstance(line, dict):
        return False
    steps = line.get("steps") or []
    if not steps and line.get("moves_san"):
        steps = [{"moves": [m], "comment": "", "arrows": []} for m in line["moves_san"]]
    starting = line.get("starting_fen")
    try:
        board = chess.Board(starting) if starting else chess.Board()
    except ValueError:
        board = chess.Board()
    target = fen_key(fen)
    for step in steps:
        if not isinstance(step, dict):
            continue
        moves = step.get("moves") or []
        if fen_key(board.fen()) == target:
            return any(sans_equal(m, move_san) for m in moves if m)
        if not moves:
            continue
        try:
            board.push_san(moves[0])
        except ValueError:
            break
    return False


async def check_book(
    analyzer: AnalyzerClient,
    fen: str,
    move_san: str,
    *,
    min_popularity: float = BOOK_MIN_POPULARITY,
) -> tuple[bool, dict[str, Any]]:
    try:
        info = await analyzer.get_json("GET", "/api/opening", params={"position": fen})
    except Exception as e:
        return False, {"error": str(e)}
    if not isinstance(info, dict):
        return False, {}
    is_book = bool(info.get("is_book") or info.get("isBook"))
    moves = info.get("moves") or []
    for m in moves:
        if not isinstance(m, dict):
            continue
        san = m.get("san") or ""
        pop = float(m.get("popularity") or 0)
        if sans_equal(san, move_san) and pop >= min_popularity:
            return True, {
                "is_book": is_book,
                "popularity": round(pop, 4),
                "opening": info.get("opening"),
            }
    return False, {"is_book": is_book, "moves_checked": len(moves)}


async def check_engine(
    analyzer: AnalyzerClient,
    fen: str,
    move_san: str,
    *,
    depth: int = DEFAULT_ENGINE_DEPTH,
    multipv: int = ENGINE_TOP_N,
    max_cp_loss: int = ENGINE_MAX_CP_LOSS,
) -> tuple[bool, dict[str, Any]]:
    try:
        payload = await analyzer.get_json(
            "POST",
            "/api/analyze/fen/multipv",
            json_body={"fen": fen, "depth": depth, "multipv": multipv},
            timeout=60.0,
        )
    except Exception as e:
        return False, {"error": str(e)}
    if not isinstance(payload, dict):
        return False, {}
    lines = payload.get("lines") or []
    if not lines:
        return False, {"error": "no engine lines"}

    board = chess.Board(fen)
    try:
        played = board.parse_san(move_san.strip())
    except ValueError:
        return False, {"error": "cannot parse move for engine check"}
    played_uci = played.uci()

    best_eval_cp: int | None = None
    best_mate: int | None = None
    move_eval_cp: int | None = None
    move_mate: int | None = None
    rank = None

    for row in lines:
        if not isinstance(row, dict):
            continue
        uci = row.get("move_uci")
        ev = row.get("eval_cp")
        mate = row.get("mate_plies")
        if uci == played_uci:
            rank = row.get("rank")
            move_eval_cp, move_mate = ev, mate
        if row.get("rank") == 1:
            best_eval_cp, best_mate = ev, mate

    if rank is None:
        return False, {"error": "move not among engine top lines", "lines": len(lines)}

    if rank == 1:
        return True, {
            "engine_rank": 1,
            "best_move_san": lines[0].get("move_san"),
            "eval_cp": best_eval_cp,
        }

    if move_mate is not None or best_mate is not None:
        ok = move_mate is not None and (best_mate is None or abs(move_mate) <= abs(best_mate) + 1)
        return ok, {
            "engine_rank": rank,
            "mate_plies": move_mate,
            "best_mate": best_mate,
        }

    if move_eval_cp is None or best_eval_cp is None:
        ok = rank <= multipv
        return ok, {
            "engine_rank": rank,
            "note": "eval unavailable; accepted on multipv rank",
        }

    board_before = chess.Board(fen)
    if board_before.turn == chess.WHITE:
        cp_loss = best_eval_cp - move_eval_cp
    else:
        cp_loss = move_eval_cp - best_eval_cp
    ok = cp_loss <= max_cp_loss
    return ok, {
        "engine_rank": rank,
        "cp_loss_vs_best": cp_loss,
        "best_move_san": lines[0].get("move_san") if lines else None,
        "eval_cp_after": move_eval_cp,
        "best_eval_cp": best_eval_cp,
    }


async def verify_opening_move(
    fen: str | None,
    move_san: str,
    *,
    moves_text: str | None = None,
    line_id: str | None = None,
    played_san: list[str] | None = None,
    theory_lines: list[str] | None = None,
    trainer: TrainerClient | None = None,
    analyzer: AnalyzerClient | None = None,
) -> dict[str, Any]:
    """
    Verification ladder: legal → repertoire (if line_id) → theory → book → engine.
    """
    trainer = trainer or TrainerClient()
    analyzer = analyzer or AnalyzerClient()
    sources_checked: list[str] = []

    resolved_fen, pos_meta, resolve_err = resolve_fen_for_verify(fen, moves_text)
    if resolve_err or not resolved_fen:
        return {
            "verdict": "reject",
            "legal": False,
            "detail": resolve_err or "no position",
            "sources_checked": ["position"],
            "position": pos_meta,
        }
    fen = resolved_fen

    legal, played_san_norm, err = check_legal(fen, move_san)
    if not legal:
        out: dict[str, Any] = {
            "verdict": "reject",
            "legal": False,
            "detail": err or "illegal move",
            "sources_checked": ["legal"],
            "fen": fen,
            "side_to_move": "white" if chess.Board(fen).turn == chess.WHITE else "black",
        }
        if pos_meta:
            out["position"] = pos_meta
        return out
    move_san_out = played_san_norm or move_san

    def _with_position(base: dict[str, Any]) -> dict[str, Any]:
        base["fen"] = fen
        if pos_meta:
            base["position"] = pos_meta
        return base

    if line_id:
        sources_checked.append("repertoire")
        if await check_repertoire(
            trainer,
            line_id=line_id,
            fen=fen,
            move_san=move_san_out,
            played_san=played_san,
        ):
            return _with_position(
                {
                    "verdict": "repertoire",
                    "legal": True,
                    "move_san": move_san_out,
                    "line_id": line_id,
                    "sources_checked": sources_checked,
                    "recommendation": "Move matches your study line.",
                }
            )

    if theory_lines:
        sources_checked.append("theory")
        if move_in_theory_texts(fen, move_san_out, theory_lines):
            return _with_position(
                {
                    "verdict": "theory",
                    "legal": True,
                    "move_san": move_san_out,
                    "sources_checked": sources_checked,
                    "recommendation": "Move appears in retrieved Wikibooks theory lines.",
                }
            )

    sources_checked.append("book")
    in_book, book_meta = await check_book(analyzer, fen, move_san_out)
    if in_book:
        return _with_position(
            {
                "verdict": "book",
                "legal": True,
                "move_san": move_san_out,
                "sources_checked": sources_checked,
                "book": book_meta,
                "recommendation": "Move is a common master-book continuation.",
            }
        )

    sources_checked.append("engine")
    engine_ok, engine_meta = await check_engine(analyzer, fen, move_san_out)
    if engine_ok:
        return _with_position(
            {
                "verdict": "engine_ok",
                "legal": True,
                "move_san": move_san_out,
                "sources_checked": sources_checked,
                "engine": engine_meta,
                "recommendation": "Not in theory/book, but engine approves (top line or small eval gap).",
            }
        )

    return _with_position(
        {
            "verdict": "reject",
            "legal": True,
            "move_san": move_san_out,
            "sources_checked": sources_checked,
            "book": book_meta,
            "engine": engine_meta,
            "recommendation": (
                "Do not recommend this move as best — it is not in your line/theory/book "
                "and the engine disapproves. Suggest the engine or book move instead."
            ),
        }
    )


async def verify_opening_move_json(
    fen: str | None,
    move_san: str,
    **kwargs: Any,
) -> str:
    result = await verify_opening_move(fen, move_san, **kwargs)
    return json.dumps(result, indent=2, ensure_ascii=False)
