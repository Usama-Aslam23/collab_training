#!/usr/bin/env python3
"""Validate all FENs in positions.py using python-chess."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import chess

from positions import POSITIONS, FenCase
from verify_labels import verify_case


def validate_case(case: FenCase) -> tuple[bool, str]:
    try:
        board = chess.Board(case.fen)
    except ValueError as exc:
        return False, f"invalid FEN: {exc}"

    if not board.is_valid():
        return False, "python-chess is_valid() returned False"

    if board.king(chess.WHITE) is None or board.king(chess.BLACK) is None:
        return False, "missing king"

    legal = board.legal_moves.count()
    if board.is_checkmate() or board.is_stalemate():
        legal = 0

    return True, f"ok ({legal} legal moves, turn={'white' if board.turn else 'black'})"


def main() -> int:
    ok_count = 0
    errors: list[dict[str, str]] = []
    validated: list[dict] = []

    label_failures: list[dict[str, str]] = []
    for case in POSITIONS:
        ok, msg = validate_case(case)
        label_ok, label_detail = verify_case(case)
        entry = {
            "id": case.id,
            "label": case.label,
            "fen": case.fen,
            "categories": case.categories,
            "notes": case.notes,
            "valid": ok,
            "validation": msg,
            "label_verified": label_ok,
            "label_detail": label_detail,
        }
        validated.append(entry)
        if ok:
            ok_count += 1
        else:
            errors.append({"id": case.id, "fen": case.fen, "error": msg})
        if not label_ok:
            label_failures.append({"id": case.id, "detail": label_detail})

    out_dir = Path(__file__).parent
    json_path = out_dir / "positions.json"
    json_path.write_text(json.dumps(validated, indent=2), encoding="utf-8")

    print(f"Validated {ok_count}/{len(POSITIONS)} positions (legality)")
    print(f"Label-verified {len(POSITIONS) - len(label_failures)}/{len(POSITIONS)} positions (semantics)")
    if errors:
        print("\nINVALID POSITIONS:")
        for err in errors:
            print(f"  [{err['id']}] {err['error']}")
            print(f"    {err['fen']}")
        return 1
    if label_failures:
        print("\nLABEL MISMATCHES (run verify_labels.py for detail):")
        for lf in label_failures:
            print(f"  [{lf['id']}] expected: {lf['detail']}")
        return 1

    print(f"Wrote {json_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
