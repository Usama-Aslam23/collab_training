"""List all unique themes from puzzles CSV (optionally from .zst).
Usage: python list_themes.py [path/to/puzzles.csv.zst]
"""

import sys
from pathlib import Path

import pandas as pd
import zstandard


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else "puzzles.csv.zst"
    path = Path(path)
    if not path.exists():
        print(f"File not found: {path}", file=sys.stderr)
        sys.exit(1)

    if path.suffix == ".zst":
        with open(path, "rb") as f:
            dctx = zstandard.ZstdDecompressor()
            with dctx.stream_reader(f) as reader:
                df = pd.read_csv(reader, dtype=str, on_bad_lines="skip")
    else:
        df = pd.read_csv(path, dtype=str, on_bad_lines="skip")

    if "Themes" not in df.columns:
        print("No 'Themes' column found.", file=sys.stderr)
        sys.exit(1)

    themes = set()
    for raw in df["Themes"].dropna():
        for t in str(raw).split():
            t = t.strip()
            if t:
                themes.add(t)

    for t in sorted(themes):
        print(t)


if __name__ == "__main__":
    main()
