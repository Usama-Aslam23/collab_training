# Position Builder

A tiny, dependency-free web app to hand-build chess positions, tag them with
positional feature labels, and save them as labeled training data.

Tactics (forks, skewers, pins, mates, forcing moves) are intentionally excluded.
The label set focuses on durable positional features: **king safety, pawn
structure, center, files & rook activity, piece activity & mobility, material
imbalances, phase & development, and (non-tactical) piece safety.**

## Run

```bash
cd game-annotation/position_builder
./run.sh
# or explicitly with an env that has python-chess:
../../platform/.venv/bin/python app.py
```

Then open http://localhost:8770

The only runtime dependency is `python-chess` (used server-side to validate every
submitted FEN). No pip install is needed if you use the `platform` venv.

## Using it

1. **Set up the board** — drag pieces from the spare trays onto the board. Drag a
   piece off the board to remove it. Use **Start / Empty / Flip** as shortcuts, or
   paste a FEN into the text box and click **Load**.
2. **Set side to move / castling / en passant** — these feed into the FEN.
3. **Click labels to add them** — the label palette on the right is grouped by
   feature area. Clicking a label adds it to the **Selected labels** panel as an
   editable card. Labels marked **+ multiple** (any with a file/square qualifier)
   can be added more than once, so you can record e.g. an open **c** file *and* an
   open **e** file, or two different isolated pawns, each as its own card. Labels
   without that badge are single-use.
4. **Set qualifiers per card** — each card shows small dropdowns/inputs to pin
   down *which file*, *which color*, or *which square* it refers to. Qualifiers are
   optional but recommended; they're stored with the submission. Remove a card
   with its × button, or clear everything with **Clear labels**.
5. **Add a note** (optional) and click **Submit position**.

The board and setup controls stay locked on the left while the label palette and
submissions list scroll independently on the right (on wide screens; the layout
stacks vertically on narrow ones).

Each submission is validated with `python-chess`:
- both kings must be present,
- the position must pass `chess.Board(fen).is_valid()` (no pawns on the back rank,
  legal side-not-to-move, sane piece counts, consistent castling rights, etc.).

Invalid positions are rejected with a clear message and **not** saved.

## Where the data goes

Valid submissions are appended to `submissions.jsonl`, one JSON object per line:

```json
{"id": "…", "ts": 1700000000, "fen": "…", "side_to_move": "white",
 "labels": [
   {"id": "king_kingside_castled", "params": {"color": "white"}},
   {"id": "isolated_pawn", "params": {"color": "white", "file": "d"}},
   {"id": "open_file", "params": {"file": "c"}}
 ],
 "note": "…"}
```

Each label is an object with an `id` and a `params` map of its qualifiers (empty
`{}` when none were set). Older string-only label lists are still accepted on load.

The **Submissions** panel lists everything saved. Each entry has:
- **Load** — push it back onto the board to review or tweak,
- **Delete** — remove it from `submissions.jsonl`.

## Files

| File | Purpose |
|------|---------|
| `app.py` | Stdlib HTTP server: serves UI, validates FENs, reads/writes submissions |
| `labels.py` | The positional label taxonomy (edit here to add/remove labels) |
| `static/index.html` | The board + label picker + submissions UI |
| `submissions.jsonl` | Your saved labeled positions (created on first submit) |
| `run.sh` | Convenience launcher |

## Adding or changing labels

Edit `LABEL_GROUPS` in `labels.py`. The UI and the server-side validation both read
from it, so a new label id is immediately selectable and accepted.

Give a label qualifiers by adding a `params` list. Reusable field builders are
provided: `_f()` (file a–h dropdown), `_c("Label")` (white/black dropdown), and
`_s("Label")` (free-text square like `d4`). Example:

```python
{"id": "doubled_pawns", "label": "Doubled pawns", "hint": "…",
 "params": [_c("Pawn color"), _f()]}
```
