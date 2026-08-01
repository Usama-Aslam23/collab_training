"""Structured opening advice for coach prefetch (theory + book/engine verify)."""

from __future__ import annotations

import re
from typing import Any

import chess

from .client import AnalyzerClient
from .move_verify import fen_key

MAX_CANDIDATES = 6


def _excerpt_around(prose: str, needle: str, *, radius: int = 420) -> str | None:
    if not prose or not needle:
        return None
    low = prose.lower()
    idx = low.find(needle.lower())
    if idx < 0:
        return None
    start = max(0, idx - radius // 3)
    end = min(len(prose), idx + len(needle) + radius)
    chunk = prose[start:end].strip()
    if start > 0:
        chunk = "…" + chunk
    if end < len(prose):
        chunk = chunk + "…"
    return chunk


def _collect_theory_excerpts(
    search_payload: dict[str, Any],
    *,
    move_label: str | None,
) -> list[dict[str, str]]:
    needles: list[str] = []
    if move_label:
        needles.extend([f"After {move_label}", f"After '''{move_label}'''", move_label])
    seen: set[str] = set()
    out: list[dict[str, str]] = []

    def add(source: str, text: str) -> None:
        key = text[:80]
        if key in seen:
            return
        seen.add(key)
        out.append({"source": source, "text": text})

    ctx = search_payload.get("context_for_agent") or ""
    if isinstance(ctx, str):
        for needle in needles:
            ex = _excerpt_around(ctx, needle)
            if ex:
                add("Wikibooks (retrieved context)", ex)
                break

    for r in search_payload.get("results") or search_payload.get("hits") or []:
        if not isinstance(r, dict):
            continue
        prose = (r.get("prose") or "").strip()
        if not prose:
            continue
        source = r.get("title") or r.get("name") or "theory"
        for needle in needles:
            ex = _excerpt_around(prose, needle)
            if ex:
                add(source, ex)
                break
    return out[:4]


def _theory_continuations_at_fen(fen: str, theory_lines: list[str]) -> list[str]:
    import sys
    from pathlib import Path

    _theory = Path(__file__).resolve().parents[2] / "opening-theory"
    if _theory.is_dir() and str(_theory) not in sys.path:
        sys.path.insert(0, str(_theory))
    from parser.moves import extract_san_tokens  # noqa: PLC0415

    fk = fen_key(fen)
    if not fk:
        return []
    out: list[str] = []
    for text in theory_lines:
        if not text or not text.strip():
            continue
        board = chess.Board()
        for san in extract_san_tokens(text):
            if fen_key(board.fen()) == fk:
                out.append(san)
                break
            try:
                board.push_san(san)
            except ValueError:
                break
    return out


async def _candidate_moves_for_position(
    fen: str,
    *,
    theory_lines: list[str],
    legal_moves_san: list[str] | None,
) -> list[str]:
    """Book top moves + theory continuations; capped — never the full legal list."""
    seen: set[str] = set()
    ordered: list[str] = []

    def add(san: str) -> None:
        s = san.strip()
        if not s or s in seen:
            return
        seen.add(s)
        ordered.append(s)

    try:
        info = await AnalyzerClient().get_json(
            "GET", "/api/opening", params={"position": fen}
        )
        if isinstance(info, dict):
            moves = sorted(
                (m for m in (info.get("moves") or []) if isinstance(m, dict)),
                key=lambda m: -(float(m.get("popularity") or 0)),
            )
            for m in moves[:4]:
                san = m.get("san") or ""
                if san:
                    add(san)
    except Exception:
        pass

    for san in _theory_continuations_at_fen(fen, theory_lines):
        add(san)

    for san in (legal_moves_san or [])[:MAX_CANDIDATES]:
        add(san)

    return ordered[:MAX_CANDIDATES]


async def build_opening_coach_brief(
    moves_text: str,
    search_payload: dict[str, Any],
) -> dict[str, Any]:
    """
    Best-move oriented brief: verified candidates + theory excerpts, not legal-move dumps.
    """
    import sys
    from pathlib import Path

    _theory = Path(__file__).resolve().parents[2] / "opening-theory"
    if _theory.is_dir() and str(_theory) not in sys.path:
        sys.path.insert(0, str(_theory))

    from search.context_enrichment import last_move_label_from_text  # noqa: PLC0415

    from .move_verify import verify_opening_move

    pos = search_payload.get("position") or {}
    stm = pos.get("side_to_move") or "?"
    applied = pos.get("moves_applied_san") or []
    move_label = last_move_label_from_text(moves_text, applied)
    theory_lines = search_payload.get("theory_lines_for_verify") or []
    fen = pos.get("fen") or ""
    candidates = await _candidate_moves_for_position(
        fen,
        theory_lines=theory_lines,
        legal_moves_san=pos.get("legal_moves_san"),
    )

    verified: list[dict[str, Any]] = []
    for mv in candidates:
        try:
            row = await verify_opening_move(
                None,
                mv,
                moves_text=moves_text,
                theory_lines=theory_lines,
            )
        except Exception as e:
            row = {"verdict": "error", "move_san": mv, "detail": str(e)}
        verified.append(
            {
                "move_san": mv,
                "verdict": row.get("verdict"),
                "recommendation": row.get("recommendation"),
                "book": row.get("book"),
                "engine": row.get("engine"),
            }
        )

    approved = [v for v in verified if v.get("verdict") in ("book", "theory", "repertoire", "engine_ok")]
    rejected = [v for v in verified if v.get("verdict") == "reject" and v.get("move_san")]

    main_move = approved[0]["move_san"] if approved else None
    excerpts = _collect_theory_excerpts(search_payload, move_label=move_label)

    opening_name = None
    for r in search_payload.get("results") or []:
        if isinstance(r, dict) and r.get("lichess_name"):
            opening_name = r["lichess_name"]
            break
        if isinstance(r, dict) and (r.get("title") or r.get("name")):
            opening_name = r.get("title") or r.get("name")
            break

    plans: list[str] = []
    for ex in excerpts:
        text = (ex.get("text") or "").strip()
        if text and len(text) > 40:
            plans.append(text[:320])
    if main_move and not plans:
        plans.append(f"Follow up after {main_move} using ideas from the retrieved theory pages.")

    return {
        "opening": opening_name,
        "eco": (search_payload.get("results") or [{}])[0].get("eco_codes") if search_payload.get("results") else None,
        "moves_text": moves_text,
        "side_to_move": stm,
        "after_move": move_label,
        "rag_hit_count": search_payload.get("hit_count", 0),
        "main_recommendation": main_move,
        "approved_moves": [v["move_san"] for v in approved],
        "rejected_mainline_candidates": [
            {"move": v["move_san"], "verdict": v.get("verdict")} for v in rejected
        ],
        "plans": list(dict.fromkeys(plans))[:4],
        "theory_excerpts": excerpts,
        "reply_instructions": (
            "Use ## Recommendation, ## Plans, ## Alternatives. "
            "Main move = main_recommendation (side_to_move). "
            "Plans = paraphrase theory_excerpts and plans. "
            "Alternatives = approved_moves only. "
            "If rag_hit_count is 0 or main_recommendation is null, say coverage is thin and avoid guessing."
        ),
    }
