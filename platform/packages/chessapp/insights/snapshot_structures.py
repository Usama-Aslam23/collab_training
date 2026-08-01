"""Structure sampling for per-game intelligence snapshots (decoupled from book exit)."""

from __future__ import annotations

from typing import Any


def collect_structures_reached(
    positions: list[dict[str, Any]],
    *,
    book_exit_ply: int | None,
    critical_plies: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """
    Unique structure IDs at tactically relevant moments — not at book exit.

    Samples: up to 3 critical plies + one middlegame anchor (after book or ~45% depth).
    """
    if not positions:
        return []

    from chessapp.analysis.services.structure_enrichment import enrich_game_position_structures

    if any((p.get("fen") or "").strip() for p in positions):
        enrich_game_position_structures(positions)

    sample_plies: list[int] = []
    critical_set: set[int] = set()
    for c in critical_plies[:3]:
        ply = int(c.get("ply") or 0)
        if ply > 0:
            sample_plies.append(ply)
            critical_set.add(ply)

    plies = [int(p.get("ply_number") or 0) for p in positions if int(p.get("ply_number") or 0) > 0]
    total_ply = max(plies) if plies else 0
    if total_ply > 0:
        anchor = int(total_ply * 0.45)
        if book_exit_ply is not None:
            anchor = max(anchor, int(book_exit_ply) + 16)
        anchor = min(anchor, total_ply)
        if anchor not in sample_plies:
            sample_plies.append(anchor)

    ply_to_pos = {int(p.get("ply_number") or 0): p for p in positions if int(p.get("ply_number") or 0) > 0}
    if not ply_to_pos:
        return []

    by_id: dict[str, dict[str, Any]] = {}
    for target_ply in sample_plies:
        pos = ply_to_pos.get(target_ply)
        if pos is None:
            nearest = min(ply_to_pos.keys(), key=lambda p: abs(p - target_ply))
            pos = ply_to_pos[nearest]
            target_ply = nearest
        moment = "critical" if target_ply in critical_set else "middlegame_anchor"
        primary = pos.get("primary_structure_id")
        ids: list[str] = []
        if primary:
            ids = [str(primary)]
        else:
            ids = [str(x) for x in (pos.get("structure_ids") or []) if x]
        for sid in ids:
            if sid in by_id:
                continue
            by_id[sid] = {
                "structure_id": sid,
                "ply": target_ply,
                "moment": moment,
            }
    return list(by_id.values())
