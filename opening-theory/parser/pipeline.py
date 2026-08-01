from __future__ import annotations

import re
from pathlib import Path

from .body import (
    extract_title,
    extract_transpositions,
    find_main_move_line,
    is_index_page,
    parse_redirect,
    parse_theory_lines,
    split_prose_and_table,
)
from .eco import parse_eco_prefix, split_filename
from .lichess import LichessIndex, LichessOpening, load_lichess_openings
from .models import TheoryLine, VariationRecord
from .moves import (
    apply_moves_to_board,
    extract_reference_lines_from_prose,
    is_continuation_only,
    merge_move_lines,
    parent_move_slug,
    sanitize_move_line,
    slug_to_moves_san,
)


def classify_page_type(
    *,
    name: str,
    body: str,
    redirect_to: str | None,
    prose: str,
    moves_san: str | None,
    line_count: int,
) -> str:
    if redirect_to:
        return "redirect"
    if is_index_page(name, body):
        return "index"
    prose_lines = [ln for ln in prose.splitlines() if ln.strip()]
    if len(prose_lines) <= 2 and not moves_san and line_count == 0:
        return "hub"
    if len(prose) > 4000 or (not moves_san and len(prose) > 1500):
        return "hub"
    return "leaf"


def build_search_text(
    *,
    name: str,
    title: str | None,
    eco_codes: list[str],
    moves_san: str | None,
    prose: str,
    lines: list[TheoryLine],
    lichess: LichessOpening | None,
) -> str:
    parts = [f"Opening: {title or name}"]
    if eco_codes:
        parts.append(f"ECO: {', '.join(eco_codes[:8])}")
        if len(eco_codes) > 8:
            parts.append(f"(+{len(eco_codes) - 8} more)")
    if lichess:
        parts.append(f"Lichess: {lichess.name} ({lichess.eco})")
    if moves_san:
        parts.append(f"Moves: {moves_san}")
    if prose:
        parts.append(prose[:2000])
    for line in lines[:8]:
        label = line.name or "Line"
        chunk = f"{label}: {line.moves_san or ''}"
        if line.eval:
            chunk += f" {line.eval}"
        parts.append(chunk.strip())
    return "\n".join(p for p in parts if p)


def parse_page_text(
    stem: str,
    body: str,
    *,
    source_file: str,
    lichess_index: LichessIndex | None = None,
) -> VariationRecord:
    eco_prefix, display_name, move_slug = split_filename(stem)
    eco_range_raw, eco_codes = parse_eco_prefix(eco_prefix)

    redirect_target = parse_redirect(body)
    prose_part, table_part = split_prose_and_table(body)
    title = extract_title(prose_part, display_name)

    raw_lines = parse_theory_lines(table_part)
    theory_lines = [
        TheoryLine(name=n, moves_san=m, eval=e, note=note)
        for n, m, e, note in raw_lines
    ]

    moves_san = resolve_moves_san(
        move_slug=move_slug,
        table_part=table_part,
        prose_part=prose_part,
    )

    moves_uci, fen, move_count, moves_ok = apply_moves_to_board(moves_san or "")

    lichess_match = (
        lichess_index.match_longest_prefix(moves_uci) if lichess_index and moves_uci else None
    )
    if lichess_match and lichess_match.eco and lichess_match.eco not in eco_codes:
        eco_codes = [*eco_codes, lichess_match.eco]

    page_type = classify_page_type(
        name=display_name,
        body=body,
        redirect_to=redirect_target,
        prose=prose_part,
        moves_san=moves_san,
        line_count=len(theory_lines),
    )
    exclude = page_type in ("index", "redirect")

    transpositions = extract_transpositions(prose_part)

    search_text = build_search_text(
        name=display_name,
        title=title,
        eco_codes=eco_codes,
        moves_san=moves_san,
        prose=prose_part,
        lines=theory_lines,
        lichess=lichess_match,
    )

    return VariationRecord(
        id=stem,
        source_file=source_file,
        eco_range_raw=eco_range_raw,
        eco_codes=eco_codes,
        name=display_name,
        title=title,
        moves_san=moves_san,
        moves_uci=moves_uci,
        fen=fen,
        move_count=move_count,
        moves_parse_ok=moves_ok,
        prose=prose_part,
        lines=theory_lines,
        transpositions=transpositions,
        page_type=page_type,
        redirect_to=redirect_target,
        exclude_from_rag=exclude,
        search_text=search_text,
        lichess_name=lichess_match.name if lichess_match else None,
        lichess_eco=lichess_match.eco if lichess_match else None,
        lichess_pgn=lichess_match.pgn if lichess_match else None,
    )


def parse_page_file(
    path: Path,
    *,
    lichess_index: LichessIndex | None = None,
) -> VariationRecord:
    body = path.read_text(encoding="utf-8")
    return parse_page_text(
        path.stem,
        body,
        source_file=str(path),
        lichess_index=lichess_index,
    )


def normalize_moves_san(moves_san: str | None) -> str | None:
    if not moves_san:
        return None
    return sanitize_move_line(moves_san) or re.sub(r"\s+", " ", moves_san).strip()


def resolve_moves_san(
    *,
    move_slug: str | None,
    table_part: str,
    prose_part: str,
) -> str | None:
    candidates: list[str] = []

    table_line = find_main_move_line(table_part, prose_part)
    if table_line:
        candidates.append(table_line)

    if move_slug and "_" in move_slug:
        candidates.append(slug_to_moves_san(move_slug))

    for ref in extract_reference_lines_from_prose(prose_part):
        candidates.append(ref)

    if move_slug:
        candidates.append(slug_to_moves_san(move_slug))

    seen: set[str] = set()
    for raw in candidates:
        moves_san = normalize_moves_san(raw)
        if not moves_san or moves_san in seen:
            continue
        seen.add(moves_san)
        _, _, _, ok = apply_moves_to_board(moves_san)
        if ok:
            return moves_san
        if is_continuation_only(moves_san):
            return moves_san
    return normalize_moves_san(candidates[0]) if candidates else None


def _apply_parsed_moves(
    record: VariationRecord,
    moves_san: str,
    *,
    lichess_index: LichessIndex | None,
) -> None:
    moves_uci, fen, move_count, moves_ok = apply_moves_to_board(moves_san)
    record.moves_san = moves_san
    record.moves_uci = moves_uci
    record.fen = fen
    record.move_count = move_count
    record.moves_parse_ok = moves_ok

    lichess_match = (
        lichess_index.match_longest_prefix(moves_uci) if lichess_index and moves_uci else None
    )
    if lichess_match:
        if lichess_match.eco and lichess_match.eco not in record.eco_codes:
            record.eco_codes = [*record.eco_codes, lichess_match.eco]
        record.lichess_name = lichess_match.name
        record.lichess_eco = lichess_match.eco
        record.lichess_pgn = lichess_match.pgn


def enrich_continuation_records(
    records: list[VariationRecord],
    *,
    lichess_index: LichessIndex | None = None,
) -> None:
    """Merge continuation-only pages with parent slugs or prose reference lines."""
    slug_index: dict[str, VariationRecord] = {}
    parents_by_ply: dict[int, list[VariationRecord]] = {}
    for rec in records:
        _, _, slug = split_filename(rec.id)
        if not slug or not rec.moves_parse_ok or not rec.moves_san:
            continue
        prev = slug_index.get(slug)
        if prev is None or (rec.move_count or 0) > (prev.move_count or 0):
            slug_index[slug] = rec
        parents_by_ply.setdefault(int(rec.move_count or 0), []).append(rec)

    # Also include non-slug records (e.g. hub/overview pages) as potential parents.
    for rec in records:
        if not rec.moves_parse_ok or not rec.moves_san:
            continue
        parents_by_ply.setdefault(int(rec.move_count or 0), []).append(rec)

    for rec in records:
        if rec.moves_parse_ok or not rec.moves_san:
            continue
        _, _, slug = split_filename(rec.id)
        merged: str | None = None

        # If this record is a continuation-only move (e.g. "5... dxc4"), try to attach it to any
        # parent line with matching ply count and ECO overlap.
        if is_continuation_only(rec.moves_san):
            # Parse "N... move" => before black move N there are 2*N-1 plies; before white move N there are 2*N-2.
            m = re.match(r"^\s*(\d+)\.\.\.\s*", rec.moves_san)
            if m:
                target_parent_ply = int(m.group(1)) * 2 - 1
                candidates = parents_by_ply.get(target_parent_ply, [])
                for parent_rec in candidates:
                    if not parent_rec.moves_san:
                        continue
                    if rec.eco_codes and parent_rec.eco_codes:
                        if not (set(rec.eco_codes) & set(parent_rec.eco_codes)):
                            continue
                    candidate = merge_move_lines(parent_rec.moves_san, rec.moves_san)
                    _, _, _, ok = apply_moves_to_board(candidate)
                    if ok:
                        merged = candidate
                        break

        if slug:
            parent_key = parent_move_slug(slug)
            while parent_key:
                parent_rec = slug_index.get(parent_key)
                if parent_rec and parent_rec.moves_san:
                    candidate = merge_move_lines(parent_rec.moves_san, rec.moves_san)
                    _, _, _, ok = apply_moves_to_board(candidate)
                    if ok:
                        merged = candidate
                        break
                parent_key = parent_move_slug(parent_key)

        if not merged:
            for ref in extract_reference_lines_from_prose(rec.prose):
                _, _, _, ok = apply_moves_to_board(ref)
                if ok:
                    merged = ref
                    break

        if merged:
            _apply_parsed_moves(rec, merged, lichess_index=lichess_index)
            rec.search_text = build_search_text(
                name=rec.name,
                title=rec.title,
                eco_codes=rec.eco_codes,
                moves_san=rec.moves_san,
                prose=rec.prose,
                lines=rec.lines,
                lichess=lichess_index.match_longest_prefix(rec.moves_uci)
                if lichess_index and rec.moves_uci
                else None,
            )


def parse_pages_dir(
    pages_dir: Path,
    *,
    lichess_index: LichessIndex | None = None,
) -> list[VariationRecord]:
    records: list[VariationRecord] = []
    for path in sorted(pages_dir.glob("*.txt")):
        records.append(parse_page_file(path, lichess_index=lichess_index))
    enrich_continuation_records(records, lichess_index=lichess_index)
    return records
