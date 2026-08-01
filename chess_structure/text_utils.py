"""Shared text cleanup for structure prose (structures/ only)."""

from __future__ import annotations

import re

SKIP_LINE = re.compile(
    r"^(https?://|Source:|Title:|Diagram\s+\d|!\[|<\w)",
    re.I,
)


def paragraphs_from_prose(text: str, *, min_len: int = 60) -> list[str]:
    """Split prose into paragraphs with boilerplate lines removed."""
    paragraphs: list[str] = []
    buf: list[str] = []
    for line in text.splitlines():
        line = line.strip()
        if not line:
            if buf:
                paragraphs.append(" ".join(buf))
                buf = []
            continue
        if SKIP_LINE.match(line) or len(line) < 12:
            continue
        buf.append(line)
    if buf:
        paragraphs.append(" ".join(buf))
    out = [p for p in paragraphs if len(p) >= min_len]
    if not out:
        cleaned = re.sub(r"\s+", " ", text).strip()
        if len(cleaned) >= min_len:
            out = [cleaned]
    return out


def chunk_paragraphs(
    paragraphs: list[str],
    *,
    max_chars: int = 1100,
    overlap_paras: int = 0,
) -> list[str]:
    """Merge paragraphs into retrieval-sized chunks."""
    if not paragraphs:
        return []
    chunks: list[str] = []
    buf: list[str] = []
    size = 0

    def flush() -> None:
        nonlocal buf, size
        if buf:
            chunks.append("\n\n".join(buf))
            if overlap_paras > 0 and len(buf) > overlap_paras:
                buf = buf[-overlap_paras:]
                size = sum(len(p) + 2 for p in buf)
            else:
                buf = []
                size = 0

    for para in paragraphs:
        if len(para) > max_chars:
            flush()
            start = 0
            while start < len(para):
                chunks.append(para[start : start + max_chars].strip())
                start += max_chars
            continue
        if size + len(para) + 2 > max_chars and buf:
            flush()
        buf.append(para)
        size += len(para) + 2
    flush()
    return chunks
