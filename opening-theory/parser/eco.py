from __future__ import annotations

import re

ECO_PART_RE = re.compile(r"^([A-E])(\d{2})$", re.I)
ECO_PREFIX_RE = re.compile(
    r"^(UNKNOWN|[A-E](?:\d{2}(?:-[A-E]?\d{0,2})?)(?:\+[A-E](?:\d{2}(?:-[A-E]?\d{0,2})?))*)$",
    re.I,
)

# Cap expansion so C60-C99 etc. stay usable without huge arrays in memory.
MAX_ECO_EXPAND = 120


def expand_eco_pair(lo: str, hi: str) -> list[str]:
    lo, hi = lo.upper(), hi.upper()
    m_lo, m_hi = ECO_PART_RE.match(lo), ECO_PART_RE.match(hi)
    if not m_lo or not m_hi:
        return [lo, hi]
    letter_lo, num_lo = m_lo.group(1), int(m_lo.group(2))
    letter_hi, num_hi = m_hi.group(1), int(m_hi.group(2))
    if letter_lo != letter_hi:
        return [lo, hi]
    if num_hi < num_lo:
        num_lo, num_hi = num_hi, num_lo
    span = num_hi - num_lo + 1
    if span > MAX_ECO_EXPAND:
        return [f"{letter_lo}{num_lo:02d}", f"{letter_hi}{num_hi:02d}"]
    return [f"{letter_lo}{n:02d}" for n in range(num_lo, num_hi + 1)]


def parse_eco_prefix(prefix: str) -> tuple[str | None, list[str]]:
    prefix = prefix.strip()
    if not prefix or prefix.upper() == "UNKNOWN":
        return (None if prefix.upper() != "UNKNOWN" else "UNKNOWN", [])

    codes: list[str] = []
    for part in prefix.split("+"):
        part = part.strip().upper()
        if "-" in part:
            lo, _, hi = part.partition("-")
            codes.extend(expand_eco_pair(lo, hi))
        elif ECO_PART_RE.match(part):
            codes.append(part.upper())
        else:
            codes.append(part)

    seen: set[str] = set()
    unique: list[str] = []
    for code in codes:
        if code not in seen:
            seen.add(code)
            unique.append(code)

    return (prefix, unique)


def split_filename(stem: str) -> tuple[str, str, str | None]:
    """
    Return (eco_prefix, display_name, move_slug).

    Examples:
      A57-A59_Benko gambit -> (A57-A59, Benko gambit, None)
      E70_KID__1.d4_1...Nf6_abc123 -> (E70, KID, 1.d4_1...Nf6_abc123)
    """
    if "_" not in stem:
        return ("UNKNOWN", stem, None)

    eco_candidate, rest = stem.split("_", 1)
    if not ECO_PREFIX_RE.match(eco_candidate):
        return ("UNKNOWN", stem, None)

    if "__" in rest:
        name, slug = rest.split("__", 1)
        slug = re.sub(r"_[a-f0-9]{6,12}$", "", slug)
        return (eco_candidate, name.strip(), slug.strip() or None)

    return (eco_candidate, rest.strip(), None)
