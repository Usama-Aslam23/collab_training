"""
Step 2: Preprocess the raw puzzles CSV into a cleaned Parquet dataset for training.

Processing steps:
  1. Read Themes column
  2. Split by spaces
  3. Normalize labels (mateIn1..mateIn5 -> mate)
  4. Keep only labels in final_labels.json (tactical motifs only)
  5. Remove duplicates per row
  6. Drop rows with no remaining labels

Usage:
  python preprocess_dataset.py --data puzzles.csv.zst --labels artifacts/final_labels.json --output cleaned_puzzles.parquet

Output Parquet columns:
  - FEN: str
  - labels: list[str] (tactical motifs only, normalized)
  - Rating: optional int (if present in the source)
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Optional

import pandas as pd
import zstandard

from labels import normalize_and_filter_themes


def load_final_labels(path: Path) -> set[str]:
    with open(path, "r") as f:
        labels = json.load(f)
    if not isinstance(labels, list) or not all(isinstance(x, str) for x in labels):
        raise ValueError("final_labels.json must be a JSON list of strings")
    return set(labels)


def load_csv_stream(path: Path, usecols: list[str], chunksize: int = 200_000):
    path = Path(path)
    if path.suffix == ".zst":
        with open(path, "rb") as f:
            dctx = zstandard.ZstdDecompressor()
            with dctx.stream_reader(f) as reader:
                yield from pd.read_csv(
                    reader,
                    usecols=usecols,
                    dtype=str,
                    on_bad_lines="skip",
                    chunksize=chunksize,
                )
    else:
        yield from pd.read_csv(
            path,
            usecols=usecols,
            dtype=str,
            on_bad_lines="skip",
            chunksize=chunksize,
        )


def main() -> None:
    p = argparse.ArgumentParser(description="Preprocess puzzles into cleaned parquet")
    p.add_argument("--data", required=True, type=str, help="Path to puzzles.csv(.zst)")
    p.add_argument("--labels", required=True, type=str, help="Path to artifacts/final_labels.json")
    p.add_argument("--output", required=True, type=str, help="Output parquet path")
    p.add_argument("--min-rating", type=int, default=None)
    p.add_argument("--max-rating", type=int, default=None)
    p.add_argument("--sample-limit", type=int, default=None, help="Limit rows for quick experiments")
    p.add_argument("--chunksize", type=int, default=200_000)
    args = p.parse_args()

    data_path = Path(args.data)
    output_path = Path(args.output)
    allowed = load_final_labels(Path(args.labels))

    usecols = ["FEN", "Themes"]
    # Rating is optional in the source
    # We'll try to read it if present by attempting a first chunk with Rating included.
    # If it fails, fall back to without Rating.
    include_rating = True
    try:
        next(load_csv_stream(data_path, usecols=["FEN", "Themes", "Rating"], chunksize=1))
    except Exception:
        include_rating = False

    if include_rating:
        usecols = ["FEN", "Themes", "Rating"]

    rows_out = []
    kept = 0
    seen = 0

    for chunk in load_csv_stream(data_path, usecols=usecols, chunksize=args.chunksize):
        if "Rating" in chunk.columns:
            rating = pd.to_numeric(chunk["Rating"], errors="coerce")
            if args.min_rating is not None:
                chunk = chunk[rating >= args.min_rating]
            if args.max_rating is not None:
                chunk = chunk[rating <= args.max_rating]

        # Normalize + filter to final labels
        labels_col = chunk["Themes"].map(lambda s: normalize_and_filter_themes(s, allowed))
        chunk = chunk.copy()
        chunk["labels"] = labels_col

        # Keep rows with at least one label
        chunk = chunk[chunk["labels"].map(len) > 0]

        # Select output columns
        out_cols = ["FEN", "labels"]
        if "Rating" in chunk.columns:
            out_cols.append("Rating")

        rows_out.append(chunk[out_cols])
        kept += len(chunk)
        seen += len(chunk)

        if args.sample_limit is not None and kept >= args.sample_limit:
            break

    if not rows_out:
        raise RuntimeError("No rows kept. Check label filtering and input file.")

    df_out = pd.concat(rows_out, ignore_index=True)
    if args.sample_limit is not None and len(df_out) > args.sample_limit:
        df_out = df_out.iloc[: args.sample_limit].reset_index(drop=True)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    df_out.to_parquet(output_path, index=False)

    print(f"Saved cleaned dataset: {output_path}")
    print(f"Rows kept: {len(df_out)}")


if __name__ == "__main__":
    main()

