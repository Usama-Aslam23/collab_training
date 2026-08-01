# FEN Review Corpus

Manually reviewable FEN positions for every major feature category in [`doc.md`](../doc.md).

## Contents

| File | Purpose |
|------|---------|
| `positions.py` | Curated corpus (110 cases) with labels and doc section tags |
| `validate.py` | Checks legality (python-chess) **and** semantics, writes `positions.json` |
| `verify_labels.py` | Asserts each FEN actually exhibits its labeled feature |
| `build_review_page.py` | Builds static `index.html` review UI |
| `index.html` | Generated review page (boards + labels + filters + verified badge) |
| `positions.json` | Validated + label-verified corpus export |

## Two levels of checking

1. **Legality** (`validate.py`): every FEN parses and `chess.Board(fen).is_valid()`.
2. **Semantics** (`verify_labels.py`): every FEN is asserted to actually show its
   claimed feature — e.g. the "hanging queen" is really attacked and undefended, the
   "skewer" move really skewers, the "mate in one" really has a mating move. Each case
   id maps to a python-chess predicate; the review page shows the verified property.

## Quick start

```bash
cd game-annotation/fen_review

# Use any env with python-chess installed, e.g.:
../../platform/.venv/bin/python validate.py          # legality + semantics -> positions.json
../../platform/.venv/bin/python verify_labels.py     # detailed semantic report
../../platform/.venv/bin/python build_review_page.py # -> index.html

# Open the review page
open index.html
```

## Workflow

1. **Validate** — `validate.py` checks legality via `chess.Board(fen).is_valid()`.
2. **Review** — open `index.html`, filter by category (§6–§23), verify each position matches its label.
3. **Promote** — once approved, copy golden FENs into `tests/fixtures.py` or golden test cases.

## Categories covered

- §6 Basic board state (check, mate, stalemate, castling, en passant)
- §7 Game phase (opening / middlegame / endgame)
- §8 Material & imbalances
- §9 Piece safety (hanging, pinned, undefended, lower-value attacks)
- §10 Pawn structure (isolated, doubled, passed, chains, majorities, center)
- §11 Open / semi-open files
- §12 Rook activity
- §13 King safety
- §14 Development
- §15–§16 Mobility & activity
- §17 Center control
- §18 Space
- §19–§20 Forcing moves & initiative
- §21 Coordination / batteries
- §22 Tactical basics
- §23 Structure tag shapes
