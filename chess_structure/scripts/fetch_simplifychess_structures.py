#!/usr/bin/env python3
"""Fetch simplifychess pawn-structure guide pages and save plain text."""

from __future__ import annotations

import re
import subprocess
from html.parser import HTMLParser
from pathlib import Path

BASE = "https://simplifychess.com/pawn-structures/"
UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36"
OUT_DIR = Path(__file__).resolve().parents[1] / "structures"

PAGES: list[tuple[str, str]] = [
    ("complete-guide-chess-pawn-structures/index.html", "complete_guide.txt"),
    ("why-learn-pawn-structures/index.html", "why_learn_pawn_structures.txt"),
    ("pawn-structure-fundamentals/index.html", "pawn_structure_fundamentals.txt"),
    ("queens-gambit-family/home.html", "queens_gambit_family_isolani.txt"),
    (
        "pawn-structure-101-queens-gambit-hanging-pawns/index.html",
        "hanging_pawns.txt",
    ),
    (
        "pawn-structure-101-queens-gambit-orthodox-exchange/index.html",
        "orthodox_exchange_carlsbad.txt",
    ),
    (
        "pawn-structure-101-kings-indian-rauzer-formation/index.html",
        "rauzer_formation.txt",
    ),
    (
        "pawn-structure-101-kings-indian-boleslavsky-wall/index.html",
        "boleslavsky_wall.txt",
    ),
    (
        "pawn-structure-101-sicilian-scheveningen/index.html",
        "scheveningen.txt",
    ),
    ("pawn-structure-101-sicilian-dragon/index.html", "dragon.txt"),
    (
        "pawn-structure-101-sicilian-maroczy-bind/index.html",
        "maroczy_bind_hedgehog.txt",
    ),
    (
        "pawn-structure-101-sicilian-boleslavsky-hole/index.html",
        "boleslavsky_hole.txt",
    ),
    ("pawn-structure-101-d5-chain/index.html", "d5_chain.txt"),
    ("pawn-structure-101-e5-chain/index.html", "e5_chain.txt"),
    ("pawn-structure-101-panov-formation/index.html", "panov_formation.txt"),
    (
        "pawn-structure-101-stonewall-formation/index.html",
        "stonewall_formation.txt",
    ),
    ("pawn-structure-101-slav-formation/index.html", "slav_formation.txt"),
    ("pawn-structure-101-caro-formation/index.html", "caro_formation.txt"),
]


class _TextExtractor(HTMLParser):
    BLOCK = frozenset({"p", "br", "h1", "h2", "h3", "h4", "h5", "h6", "li", "tr"})

    def __init__(self) -> None:
        super().__init__()
        self._parts: list[str] = []
        self._skip = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in ("script", "style", "noscript"):
            self._skip += 1
        elif self._skip == 0 and tag in self.BLOCK:
            self._parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in ("script", "style", "noscript") and self._skip:
            self._skip -= 1
        elif self._skip == 0 and tag in self.BLOCK:
            self._parts.append("\n")

    def handle_data(self, data: str) -> None:
        if self._skip == 0 and data.strip():
            self._parts.append(data.strip() + " ")

    def text(self) -> str:
        raw = "".join(self._parts)
        raw = re.sub(r"[ \t]+\n", "\n", raw)
        lines = [re.sub(r"\s+", " ", line).strip() for line in raw.splitlines()]
        paragraphs = [line for line in lines if line]
        merged: list[str] = []
        for para in paragraphs:
            if merged and _should_merge_paragraph(merged[-1], para):
                merged[-1] = f"{merged[-1]} {para}"
                continue
            merged.append(para)
        return "\n\n".join(merged)


def _should_merge_paragraph(previous: str, nxt: str) -> bool:
    if re.search(r'[.!?:]["\')]*$', previous):
        return False
    if re.match(r"^(Diagram|Game|Chapter|Section|FAQ)\b", nxt):
        return False
    if len(nxt) > 140 and nxt[0].isupper() and " " in nxt[:40]:
        return False
    return True


def fetch_html(path: str) -> str:
    url = BASE + path
    proc = subprocess.run(
        ["curl", "-sL", "-A", UA, url],
        capture_output=True,
        text=True,
        check=True,
    )
    return proc.stdout


def extract_entry_html(html: str) -> str:
    m = re.search(
        r'<div class="entry-content">(.*?)</div>\s*<!--\s*\.entry-content\s*-->',
        html,
        flags=re.DOTALL | re.IGNORECASE,
    )
    if m:
        return m.group(1)
    m = re.search(r"<article[^>]*>(.*)</article>", html, flags=re.DOTALL | re.IGNORECASE)
    if m:
        return m.group(1)
    raise ValueError("No entry content found")


def extract_title(html: str) -> str:
    m = re.search(
        r'<h1[^>]*class="[^"]*entry-title[^"]*"[^>]*>(.*?)</h1>',
        html,
        flags=re.DOTALL | re.IGNORECASE,
    )
    if m:
        return re.sub(r"<[^>]+>", "", m.group(1)).strip()
    m = re.search(r"<title>(.*?)</title>", html, flags=re.DOTALL | re.IGNORECASE)
    if m:
        return re.sub(r"\s*[-|].*$", "", m.group(1)).strip()
    return ""


def html_to_text(html: str) -> tuple[str, str]:
    title = extract_title(html)
    fragment = extract_entry_html(html)
    parser = _TextExtractor()
    parser.feed(fragment)
    return title, parser.text()


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for path, filename in PAGES:
        print(f"Fetching {path} -> {filename}")
        html = fetch_html(path)
        title, body = html_to_text(html)
        out = OUT_DIR / filename
        header = f"Source: {BASE}{path}\nTitle: {title}\n\n"
        out.write_text(header + body + "\n", encoding="utf-8")
        print(f"  wrote {len(body)} chars")
    print(f"Done. {len(PAGES)} files in {OUT_DIR}")


if __name__ == "__main__":
    main()
