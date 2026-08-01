from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from chessapp.insights.knowledge.parser.moves import apply_moves_to_board, extract_san_tokens

from .context_enrichment import (
    build_parent_context,
    last_move_label_from_text,
    node_parent_id,
    record_is_thin,
    transposition_peers,
)
from .embeddings import DEFAULT_STORE, EmbeddingStore, embed_query

_INDEX_DIR = Path(__file__).resolve().parents[1] / "index"
DEFAULT_INDEX = (
    _INDEX_DIR / "variations_from_xml.jsonl"
    if (_INDEX_DIR / "variations_from_xml.jsonl").is_file()
    else _INDEX_DIR / "variations.jsonl"
)

MOVE_IN_QUERY_RE = re.compile(
    r"\d+\.{1,3}\s*(?:[KQRBN]?[a-h]?[1-8]?x?[a-h][1-8](?:=[QRBN])?|O-O-O|O-O)",
    re.I,
)
CONTINUATION_FRAGMENT_RE = re.compile(r"\b\d+\.\.\.\s*\S+|\b\d+\.\s*\S+", re.I)
WORD_RE = re.compile(r"[a-z0-9]+", re.I)

KEYWORD_WEIGHT = 0.35
VECTOR_WEIGHT = 0.65

_index_cache: dict[str, "VariationIndex"] = {}


@dataclass
class SearchHit:
    id: str
    score: float
    match_kind: str
    record: dict[str, Any]
    also_reachable_via: list[dict[str, str]] = field(default_factory=list)
    parent_context: str | None = None

    def to_dict(self) -> dict[str, Any]:
        out = {
            "id": self.id,
            "score": round(self.score, 4),
            "match_kind": self.match_kind,
            **self.summary_fields(),
        }
        if self.also_reachable_via:
            out["also_reachable_via"] = self.also_reachable_via
        if self.parent_context:
            out["parent_context"] = self.parent_context
        return out

    def summary_fields(self) -> dict[str, Any]:
        r = self.record
        return {
            "name": r.get("name"),
            "title": r.get("title"),
            "eco_codes": r.get("eco_codes") or [],
            "eco_range_raw": r.get("eco_range_raw"),
            "lichess_name": r.get("lichess_name"),
            "lichess_eco": r.get("lichess_eco"),
            "moves_san": r.get("moves_san"),
            "moves_uci": r.get("moves_uci"),
            "page_type": r.get("page_type"),
            "prose": r.get("prose"),
            "lines": r.get("lines") or [],
            "transpositions": r.get("transpositions") or [],
            "source_file": r.get("source_file"),
            "thin_page": record_is_thin(r),
        }


AMBIGUOUS_CONTINUATION_GUIDANCE = (
    "This query names moves from the middle of a line without the moves from 1. "
    "or an opening name, so the position is ambiguous across many openings. "
    "Ask the user for (1) the full move order from move 1, (2) a FEN, or "
    "(3) the opening name (e.g. Yugoslav Attack, Semi-Slav). "
    "Do not invent plans or cite theory until the line is anchored."
)

_OPENING_ANCHOR_STOP = frozenset(
    {
        "the",
        "a",
        "an",
        "in",
        "of",
        "what",
        "how",
        "is",
        "are",
        "after",
        "about",
        "ideas",
        "white",
        "black",
        "move",
        "moves",
        "line",
        "play",
        "played",
        "happens",
        "when",
        "should",
        "respond",
        "idea",
        "plans",
        "plan",
        "typical",
        "main",
        "variation",
        "defence",
        "defense",
        "opening",
        "attack",
        "vs",
        "and",
        "or",
        "for",
        "to",
        "from",
        "with",
        "without",
        "this",
        "that",
        "why",
        "does",
        "do",
        "can",
        "will",
        "it",
    }
)


@dataclass
class SearchResult:
    query: str
    query_type: str
    query_uci: str | None
    hits: list[SearchHit] = field(default_factory=list)
    anchoring_required: bool = False
    guidance: str | None = None
    effective_query: str | None = None
    conversation_anchored: bool = False
    position: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        results = [h.to_dict() for h in self.hits]
        theory_lines: list[str] = []
        for h in self.hits:
            r = h.record
            ms = r.get("moves_san")
            if ms and isinstance(ms, str):
                theory_lines.append(ms)
            for line in r.get("lines") or []:
                if isinstance(line, str) and line.strip():
                    theory_lines.append(line)
        out: dict[str, Any] = {
            "query": self.query,
            "query_type": self.query_type,
            "query_uci": self.query_uci,
            "hit_count": len(self.hits),
            "results": results,
            "hits": results,
            "theory_lines_for_verify": theory_lines,
        }
        if self.position:
            out["position"] = self.position
        if self.anchoring_required:
            out["anchoring_required"] = True
        if self.guidance:
            out["guidance"] = self.guidance
        if self.conversation_anchored and self.effective_query:
            out["conversation_anchored"] = True
            out["effective_query"] = self.effective_query
        return out


class VariationIndex:
    def __init__(
        self,
        records: list[dict[str, Any]],
        *,
        embeddings: EmbeddingStore | None = None,
    ) -> None:
        self.records = records
        self.searchable = [r for r in records if not r.get("exclude_from_rag")]
        self._by_id = {r["id"]: r for r in self.searchable}
        self._by_fen_key: dict[str, list[dict[str, Any]]] = {}
        self.embeddings = embeddings or EmbeddingStore()
        self._position_rows: list[tuple[list[str], dict[str, Any]]] = []
        for r in self.searchable:
            if not r.get("moves_parse_ok") or not r.get("moves_uci"):
                continue
            tokens = r["moves_uci"].split()
            if tokens:
                self._position_rows.append((tokens, r))
            fk = fen_key(r.get("fen"))
            if fk:
                self._by_fen_key.setdefault(fk, []).append(r)

        for recs in self._by_fen_key.values():
            recs.sort(key=lambda x: -(int(x.get("move_count") or 0)))

    def enrich_hits(self, hits: list[SearchHit]) -> list[SearchHit]:
        for hit in hits:
            fk = fen_key(hit.record.get("fen"))
            hit.also_reachable_via = transposition_peers(
                hit.id, fk, self._by_fen_key
            )
            hit.parent_context = build_parent_context(hit.record, self._by_id)
        return hits

    def _supplement_hits_for_next_move_prose(
        self,
        hits: list[SearchHit],
        *,
        moves_text: str,
        position: dict[str, Any],
    ) -> list[SearchHit]:
        """When the user asks what to play after move N, prefer an ancestor page that discusses N."""
        applied = position.get("moves_applied_san") or []
        label = last_move_label_from_text(moves_text, applied)
        if not label or not hits:
            return hits
        needles = (
            f"after {label.lower()}",
            f"after '''{label}'''".lower(),
            label.lower(),
        )
        existing = {h.id for h in hits}
        pid = node_parent_id(hits[0].id)
        for _ in range(5):
            if not pid or pid in existing:
                pid = node_parent_id(pid) if pid else None
                continue
            parent = self._by_id.get(pid)
            if not parent:
                break
            prose = (parent.get("prose") or "").lower()
            if any(n in prose for n in needles):
                extra = SearchHit(
                    id=pid,
                    score=hits[0].score + 0.15,
                    match_kind="parent_next_move",
                    record=parent,
                )
                return [extra] + hits
            pid = node_parent_id(pid)
        return hits

    def _finalize(self, result: SearchResult) -> SearchResult:
        if result.hits:
            result.hits = self.enrich_hits(result.hits)
        return result

    @classmethod
    def load(
        cls,
        path: Path | None = None,
        *,
        embeddings_path: Path | None = None,
    ) -> VariationIndex:
        path = path or DEFAULT_INDEX
        records: list[dict[str, Any]] = []
        with path.open(encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if line:
                    records.append(json.loads(line))
        emb = EmbeddingStore(embeddings_path or DEFAULT_STORE)
        return cls(records, embeddings=emb)

    def search(self, query: str, *, top_k: int = 3) -> SearchResult:
        query = query.strip()
        if not query:
            return self._finalize(
                SearchResult(query=query, query_type="empty", query_uci=None)
            )

        if is_ambiguous_continuation(query):
            return SearchResult(
                query=query,
                query_type="ambiguous_continuation",
                query_uci=None,
                anchoring_required=True,
                guidance=AMBIGUOUS_CONTINUATION_GUIDANCE,
            )

        query_uci, query_fen_key, _moves_ok = query_to_uci(query)
        if query_fen_key:
            hits = self._search_fen(query_fen_key, top_k=top_k)
            if hits:
                return self._finalize(
                    SearchResult(
                        query=query,
                        query_type="fen",
                        query_uci=query_uci,
                        hits=hits,
                    )
                )

        if query_uci:
            hits = self._search_position(query_uci, top_k=top_k)
            if hits:
                return self._finalize(
                    SearchResult(
                        query=query,
                        query_type="position",
                        query_uci=query_uci,
                        hits=hits,
                    )
                )

        hits, query_type = self._search_hybrid(query, top_k=top_k)
        if hits:
            return self._finalize(
                SearchResult(
                    query=query,
                    query_type=query_type,
                    query_uci=query_uci,
                    hits=hits,
                )
            )

        if is_continuation_fragment(query) and has_opening_anchor(query):
            frag_hits = self._search_line_fragment(query, top_k=top_k)
            if frag_hits:
                return self._finalize(
                    SearchResult(
                        query=query,
                        query_type="continuation",
                        query_uci=query_uci,
                        hits=frag_hits,
                    )
                )

        return self._finalize(
            SearchResult(
                query=query,
                query_type=query_type,
                query_uci=query_uci,
                hits=hits,
            )
        )

    def _search_hybrid(self, query: str, *, top_k: int) -> tuple[list[SearchHit], str]:
        keyword_hits = self._search_text(query, top_k=top_k * 4)
        if not self.embeddings.available:
            return keyword_hits[:top_k], "text"

        try:
            q_vec = embed_query(query, model=self.embeddings.model or None)
        except Exception:
            return keyword_hits[:top_k], "text"

        vector_hits = self.embeddings.search(q_vec, top_k=top_k * 4)
        merged = _merge_hybrid_scores(
            keyword_hits,
            vector_hits,
            self._by_id,
            top_k=top_k,
        )
        return merged, "hybrid"

    def _search_position(self, query_uci: str, *, top_k: int) -> list[SearchHit]:
        query_tokens = query_uci.split()
        min_shared = 2 if len(query_tokens) >= 2 else 1
        scored: list[SearchHit] = []
        for row_tokens, record in self._position_rows:
            shared = common_prefix_len(query_tokens, row_tokens)
            if shared < min_shared:
                continue
            score = _position_score(query_tokens, row_tokens)
            if score <= 0:
                continue
            scored.append(
                SearchHit(
                    id=record["id"],
                    score=score,
                    match_kind="position",
                    record=record,
                )
            )
        scored.sort(key=lambda h: (-h.score, -len(h.record.get("moves_uci") or "")))
        return _dedupe_hits(scored, top_k=top_k)

    def _search_fen(self, fk: str, *, top_k: int) -> list[SearchHit]:
        recs = self._by_fen_key.get(fk) or []
        out: list[SearchHit] = []
        for r in recs[: max(top_k * 4, 12)]:
            score = float(r.get("move_count") or 0)
            out.append(SearchHit(id=r["id"], score=score, match_kind="fen", record=r))
        out.sort(key=lambda h: (-h.score, h.id))
        return _dedupe_hits(out, top_k=top_k)

    def _search_text(self, query: str, *, top_k: int) -> list[SearchHit]:
        q_lower = query.lower()
        q_words = set(WORD_RE.findall(q_lower))
        q_words -= {"the", "a", "an", "in", "of", "what", "how", "is", "are", "after", "about", "ideas"}

        scored: list[SearchHit] = []
        for record in self.searchable:
            score = _text_score(record, q_lower, q_words)
            if score <= 0:
                continue
            scored.append(
                SearchHit(
                    id=record["id"],
                    score=score,
                    match_kind="text",
                    record=record,
                )
            )
        scored.sort(key=lambda h: (-h.score, h.id))
        return _dedupe_hits(scored, top_k=top_k)

    def _search_line_fragment(self, query: str, *, top_k: int) -> list[SearchHit]:
        q = " ".join(query.strip().split())
        q_lower = q.lower()
        q_tokens = [t.lower() for t in extract_san_tokens(q)]
        q_move_nums = set(int(n) for n in re.findall(r"\b(\d+)\.\.\.|\b(\d+)\.", q) for n in n if n)
        scored: list[SearchHit] = []
        for record in self.searchable:
            score = 0.0
            # Prefer exact containment in a theory line.
            for ln in record.get("lines") or []:
                mv = (ln.get("moves_san") if isinstance(ln, dict) else None) or ""
                if not mv:
                    continue
                mv_low = mv.lower()
                if q_move_nums:
                    mv_nums = set(int(x) for x in re.findall(r"\b(\d+)\.", mv))
                    # Require all mentioned move numbers to exist in the candidate line.
                    if not q_move_nums.issubset(mv_nums):
                        continue
                # Require query SAN tokens to appear in-order in the candidate line.
                if q_tokens:
                    mv_tokens = [t.lower() for t in extract_san_tokens(mv)]
                    if not mv_tokens:
                        continue
                    # subsequence check
                    j = 0
                    for tok in mv_tokens:
                        if j < len(q_tokens) and tok == q_tokens[j]:
                            j += 1
                    if j < len(q_tokens):
                        continue

                if q_lower in mv_low:
                    score += 5.0
                else:
                    # Token overlap fallback
                    toks = set(WORD_RE.findall(q_lower))
                    mv_toks = set(WORD_RE.findall(mv_low))
                    if toks and toks <= mv_toks:
                        score += 2.5
            # If it also appears in prose/moves_san, small bump.
            if q_lower in (record.get("prose") or "").lower():
                score += 0.5
            if q_lower in (record.get("moves_san") or "").lower():
                score += 1.0
            if score <= 0:
                continue
            # Prefer leaf nodes over hubs for continuations.
            if record.get("page_type") == "leaf":
                score *= 1.15
            scored.append(
                SearchHit(id=record["id"], score=score, match_kind="line_fragment", record=record)
            )
        scored.sort(key=lambda h: (-h.score, h.id))
        return _dedupe_hits(scored, top_k=top_k)


def fen_key(fen: str | None) -> str | None:
    if not fen:
        return None
    parts = fen.split()
    if len(parts) < 4:
        return None
    return " ".join(parts[:4])


def query_to_uci(query: str) -> tuple[str | None, str | None, bool]:
    """
    Attempt to parse a move sequence embedded in a free-form query.

    Returns (uci, ok) where ok indicates full parse; uci may be a valid prefix even if ok=False.
    """
    if not MOVE_IN_QUERY_RE.search(query):
        return None, None, False

    # Common user typo: missing space before move number, e.g. "Nf64." -> "Nf6 4."
    normalized = re.sub(r"([A-Za-z][a-h]?[1-8])(\d+)\.", r"\1 \2.", query)
    normalized = re.sub(r"(\d+\.)(?=[A-Za-z])", r"\1 ", normalized)
    normalized = re.sub(r"(\d+\.\.\.)(?=[A-Za-z])", r"\1 ", normalized)

    uci, fen, _ply, ok = apply_moves_to_board(normalized)
    # If the line contains an illegal or impossible move (ok=False), still return the parsed prefix.
    return uci, fen_key(fen), ok


def _text_without_moves(query: str) -> str:
    q = CONTINUATION_FRAGMENT_RE.sub(" ", query)
    q = MOVE_IN_QUERY_RE.sub(" ", q)
    return q


def has_opening_anchor(query: str) -> bool:
    """True when the query names an opening (not just mid-game move tokens)."""
    if re.search(r"\b[A-E]\d{2}(?:[-–]\d{2})?\b", query, re.I):
        return True
    words = [
        w
        for w in WORD_RE.findall(_text_without_moves(query).lower())
        if w not in _OPENING_ANCHOR_STOP
    ]
    if len(words) >= 2:
        return True
    return len(words) == 1 and len(words[0]) >= 5


def is_continuation_fragment(query: str) -> bool:
    q = query.strip()
    if not q:
        return False
    if "1." in q:
        return False
    # Needs at least one numbered move token.
    if not CONTINUATION_FRAGMENT_RE.search(q):
        return False
    # If it's only opening names with numbers like "2.Qh5" we don't want to treat it as continuation.
    # Heuristic: require a black-move token ("...") OR at least 2 numbered move tokens.
    if "..." in q:
        return True
    return len(re.findall(r"\b\d+\.", q)) >= 2


def is_ambiguous_continuation(query: str) -> bool:
    """Mid-line moves with no opening name and no replayable position from move 1."""
    if not is_continuation_fragment(query):
        return False
    if has_opening_anchor(query):
        return False
    _uci, fk, _ok = query_to_uci(query)
    return fk is None


def enrich_search_query_from_conversation(
    query: str,
    conversation_messages: list[dict[str, Any]] | None,
) -> tuple[str, bool]:
    """
    Prepend opening context from earlier chat turns when the current query is an
    unanchored continuation fragment (e.g. follow-up "9...Nxd4" after discussing Dragon).
    """
    if not conversation_messages or not is_ambiguous_continuation(query):
        return query, False

    q_norm = " ".join(query.split())

    for msg in reversed(conversation_messages):
        if msg.get("role") != "user":
            continue
        content = (msg.get("content") or "").strip()
        if not content or " ".join(content.split()) == q_norm:
            continue
        if has_opening_anchor(content):
            return f"{content}; {query}", True

    for msg in reversed(conversation_messages):
        if msg.get("role") != "assistant":
            continue
        content = (msg.get("content") or "").strip()
        if not content or len(content) > 800:
            content = content[:800]
        if has_opening_anchor(content):
            return f"{content}; {query}", True

    return query, False


def common_prefix_len(a: list[str], b: list[str]) -> int:
    n = 0
    for x, y in zip(a, b):
        if x != y:
            break
        n += 1
    return n


def _position_score(query_tokens: list[str], row_tokens: list[str]) -> float:
    shared = common_prefix_len(query_tokens, row_tokens)
    if shared == 0:
        return 0.0
    # Prefer the deepest matching line (largest shared prefix).
    q_len, r_len = len(query_tokens), len(row_tokens)
    score = float(shared)
    # Slightly prefer exact line matches over mere prefixes.
    if shared == r_len and r_len <= q_len:
        score += 0.25
    elif shared == q_len and q_len < r_len:
        score += 0.10
    # Penalize overly broad hub pages that match only the first couple moves.
    if r_len <= 2:
        eco_codes = row_tokens  # placeholder to keep structure; record-level penalty happens elsewhere
        score -= 0.25
    return max(0.0, score)


def _text_score(record: dict[str, Any], q_lower: str, q_words: set[str]) -> float:
    if not q_words:
        return 0.0

    fields = [
        (record.get("name") or "", 3.0),
        (record.get("title") or "", 2.5),
        (record.get("lichess_name") or "", 3.0),
        (record.get("search_text") or "", 1.0),
    ]
    score = 0.0
    for text, weight in fields:
        t = text.lower()
        if not t:
            continue
        if q_lower in t or t in q_lower:
            score += weight * 2
        field_words = set(WORD_RE.findall(t))
        overlap = q_words & field_words
        if overlap:
            score += weight * len(overlap) / len(q_words)

    eco_codes = record.get("eco_codes") or []
    if len(eco_codes) > 24:
        score *= 0.35
    elif len(eco_codes) > 10:
        score *= 0.65

    if record.get("page_type") == "leaf":
        score *= 1.1
    elif record.get("page_type") == "hub":
        score *= 0.55
    return score


def _dedupe_hits(hits: list[SearchHit], *, top_k: int) -> list[SearchHit]:
    seen: set[str] = set()
    out: list[SearchHit] = []
    for hit in hits:
        if hit.id in seen:
            continue
        seen.add(hit.id)
        out.append(hit)
        if len(out) >= top_k:
            break
    return out


def _normalize_scores(hits: list[SearchHit]) -> dict[str, float]:
    if not hits:
        return {}
    max_s = max(h.score for h in hits) or 1.0
    return {h.id: h.score / max_s for h in hits}


def _merge_hybrid_scores(
    keyword_hits: list[SearchHit],
    vector_hits: list[tuple[str, float]],
    by_id: dict[str, dict[str, Any]],
    *,
    top_k: int,
) -> list[SearchHit]:
    kw = _normalize_scores(keyword_hits)
    vec_raw = {vid: score for vid, score in vector_hits}
    max_v = max(vec_raw.values()) if vec_raw else 1.0
    vec = {vid: s / max_v for vid, s in vec_raw.items()}

    all_ids = set(kw) | set(vec)
    combined: list[SearchHit] = []
    for vid in all_ids:
        record = by_id.get(vid)
        if not record:
            continue
        score = KEYWORD_WEIGHT * kw.get(vid, 0.0) + VECTOR_WEIGHT * vec.get(vid, 0.0)
        if score <= 0:
            continue
        kind = "hybrid"
        if kw.get(vid, 0) > 0 and vec.get(vid, 0) > 0:
            kind = "hybrid"
        elif vec.get(vid, 0) > 0:
            kind = "semantic"
        else:
            kind = "text"
        combined.append(SearchHit(id=vid, score=score, match_kind=kind, record=record))

    combined.sort(key=lambda h: (-h.score, h.id))
    return _dedupe_hits(combined, top_k=top_k)


def get_index(
    path: Path | None = None,
    *,
    embeddings_path: Path | None = None,
) -> VariationIndex:
    key = f"{path or DEFAULT_INDEX}|{embeddings_path or DEFAULT_STORE}"
    if key not in _index_cache:
        _index_cache[key] = VariationIndex.load(
            Path(path) if path else None,
            embeddings_path=embeddings_path,
        )
    return _index_cache[key]


def _attach_parsed_position(result: SearchResult, moves_source: str) -> SearchResult:
    from .position import position_from_moves_text

    pos = position_from_moves_text(moves_source)
    if pos.get("ok"):
        result.position = pos
    return result


def search(
    query: str,
    *,
    top_k: int = 3,
    index_path: Path | None = None,
    embeddings_path: Path | None = None,
    conversation_messages: list[dict[str, Any]] | None = None,
) -> SearchResult:
    original = query.strip()
    effective, conv_anchored = enrich_search_query_from_conversation(
        original, conversation_messages
    )
    result = get_index(index_path, embeddings_path=embeddings_path).search(
        effective, top_k=top_k
    )
    from .position import extract_moves_query_from_user_text

    moves_span = extract_moves_query_from_user_text(effective) or extract_moves_query_from_user_text(
        original
    )
    if moves_span:
        result = _attach_parsed_position(result, moves_span)
        if result.position and result.hits:
            idx = get_index(index_path, embeddings_path=embeddings_path)
            result.hits = idx._supplement_hits_for_next_move_prose(
                result.hits,
                moves_text=moves_span,
                position=result.position,
            )[:top_k]

    if not conv_anchored:
        return result
    merged = SearchResult(
        query=original,
        query_type=result.query_type,
        query_uci=result.query_uci,
        hits=result.hits,
        anchoring_required=result.anchoring_required,
        guidance=result.guidance,
        effective_query=effective,
        conversation_anchored=True,
        position=result.position,
    )
    if moves_span:
        if not merged.position:
            merged = _attach_parsed_position(merged, moves_span)
        if merged.position and merged.hits:
            idx = get_index(index_path, embeddings_path=embeddings_path)
            merged.hits = idx._supplement_hits_for_next_move_prose(
                merged.hits,
                moves_text=moves_span,
                position=merged.position,
            )[:top_k]
    return merged


def format_hit_for_agent(hit: SearchHit) -> str:
    """Compact context block for LLM augmentation."""
    r = hit.summary_fields()
    display = r.get("lichess_name") or r.get("title") or r.get("name")
    eco = r.get("lichess_eco") or (r.get("eco_codes") or [None])[0]
    parts = [f"### {display}" + (f" ({eco})" if eco else "")]
    if r.get("moves_san"):
        parts.append(f"Line: {r['moves_san']}")
    if r.get("prose"):
        parts.append(r["prose"][:1200])
    lines = r.get("lines") or []
    if lines:
        parts.append("Main theory lines:")
        for ln in lines[:6]:
            label = ln.get("name") or "Line"
            mv = ln.get("moves_san") or ""
            ev = ln.get("eval") or ""
            parts.append(f"- {label}: {mv} {ev}".strip())
    if hit.parent_context:
        parts.append(hit.parent_context[:1600])
    if hit.also_reachable_via:
        aliases = ", ".join(
            p.get("title") or p.get("id", "") for p in hit.also_reachable_via[:4]
        )
        parts.append(f"Also reachable via (transposition): {aliases}")
    parts.append(f"Source: {hit.id}")
    return "\n\n".join(parts)
