# Chess Position Feature Extractor

Independent, deterministic FEN → structured JSON feature layer for game annotation.

See [doc.md](doc.md) for the full specification. This package implements **First Production Scope** (§30).

## Tests

```bash
cd game-annotation
pip install -r requirements.txt
pytest tests/ -v
```

Position-builder FENs in `position_builder/submissions.jsonl` are loaded automatically by `tests/test_submissions.py` and checked against every supported label.

## Usage

```python
from position_features import extract_features

report = extract_features("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1")
print(report["game_phase"]["phase"])
print(report["piece_safety"]["white_hanging"])
print(report["king_safety"]["white"]["pawn_cover"])
```

## Design

- **Deterministic** — same FEN → same output for FEN-only features
- **Evidence-first** — raw facts with supporting geometry, not scores
- **Modular** — each feature group is independently callable
- **Independent** — does not import `chess_structure` or platform packages (pawn helpers were copied/adapted)

## Version

`feature_extractor_version` is currently `1.4.0`. Bump it when extraction rules change.

v1.4.0 adds `development` (§14, FEN + optional move history), `tactical_basics` (§22, local candidates; optional ChessGrammar verify), and `structure_tags` (§23, phase-gated).
