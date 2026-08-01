"""
Step 1: Analyze the raw Lichess puzzle dataset labels and produce a cleaned label set.

Only counts tactical labels (TACTICAL_LABELS). Drops labels with fewer than min_count occurrences.

Usage:
  python analyze_and_clean_labels.py /path/to/puzzles.csv.zst --output-dir artifacts

Outputs (in --output-dir):
  - label_counts.json: counts for tactical labels only (after mateIn* -> mate)
  - final_labels.json: labels with count >= min_count, sorted by frequency desc
"""

from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
from typing import Iterable

import pandas as pd
import zstandard

from labels import TACTICAL_LABELS, normalize_label


def iter_theme_tokens(raw_themes: Iterable[str]) -> Iterable[str]:
    for raw in raw_themes:
        if raw is None:
            continue
        for tok in str(raw).split():
            tok = tok.strip()
            if tok:
                yield tok


def load_themes_only(path: Path, chunksize: int = 250_000) -> Iterable[pd.Series]:
    """Stream-read only the Themes column from a CSV (optionally .zst)."""
    path = Path(path)
    if path.suffix == ".zst":
        with open(path, "rb") as f:
            dctx = zstandard.ZstdDecompressor()
            with dctx.stream_reader(f) as reader:
                for chunk in pd.read_csv(
                    reader,
                    usecols=["Themes"],
                    dtype=str,
                    on_bad_lines="skip",
                    chunksize=chunksize,
                ):
                    yield chunk["Themes"]
    else:
        for chunk in pd.read_csv(
            path,
            usecols=["Themes"],
            dtype=str,
            on_bad_lines="skip",
            chunksize=chunksize,
        ):
            yield chunk["Themes"]


def save_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w") as f:
        json.dump(data, f, indent=2)


def main() -> None:
    p = argparse.ArgumentParser(description="Analyze and clean Themes labels (tactical only)")
    p.add_argument("data", type=str, help="Path to puzzles.csv or puzzles.csv.zst")
    p.add_argument("--output-dir", type=str, default="artifacts", help="Output directory")
    p.add_argument("--min-count", type=int, default=5000, help="Minimum label frequency to keep")
    p.add_argument("--top-k", type=int, default=50, help="Print top-K labels by frequency")
    p.add_argument("--chunksize", type=int, default=250_000, help="CSV chunk size")
    args = p.parse_args()

    data_path = Path(args.data)
    out_dir = Path(args.output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    counts: Counter[str] = Counter()

    for themes_chunk in load_themes_only(data_path, chunksize=args.chunksize):
        for tok in iter_theme_tokens(themes_chunk):
            norm = normalize_label(tok)
            if norm is not None:
                counts[norm] += 1

    # Keep only labels with count >= min_count (and only tactical labels are in counts)
    final = [label for label, c in counts.most_common() if c >= args.min_count]
    final_counts = [(label, counts[label]) for label in final]

    print("Label frequencies after filtering:")
    for label, c in final_counts:
        print(f"{label}: {c:,}")

    print(f"Total unique tactical labels (before min-count): {len(counts)}")
    print(f"Final labels (count >= {args.min_count}): {len(final)}")

    save_json(out_dir / "label_counts.json", dict(counts.most_common()))
    save_json(out_dir / "final_labels.json", final)


if __name__ == "__main__":
    main()
