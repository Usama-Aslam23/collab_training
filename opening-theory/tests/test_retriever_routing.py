"""Unit tests for opening-theory search routing heuristics."""

from __future__ import annotations

import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from search.retriever import (  # noqa: E402
    enrich_search_query_from_conversation,
    has_opening_anchor,
    is_ambiguous_continuation,
    is_continuation_fragment,
    search,
)


def test_continuation_fragment_detected() -> None:
    assert is_continuation_fragment("9...Nxd4 10. Bxd4")
    assert not is_continuation_fragment("1. e4 c5 2. Nf3")


def test_ambiguous_without_anchor() -> None:
    assert is_ambiguous_continuation("what happens after 9...Nxd4 10. Bxd4")
    assert not is_ambiguous_continuation("Yugoslav Attack: 9...Nxd4 10. Bxd4")


def test_has_opening_anchor() -> None:
    assert has_opening_anchor("Semi-Slav Botvinnik: 6. e4 b5")
    assert has_opening_anchor("B90")
    assert not has_opening_anchor("9...Nxd4 10. Bxd4")


def test_full_line_not_ambiguous() -> None:
    q = "1. e4 c5 2. Nf3 d6 3. d4 cxd4 4. Nxd4 Nf6 5. Nc3 a6"
    assert not is_ambiguous_continuation(q)
    assert not is_continuation_fragment(q)


def test_enrich_from_prior_user_message() -> None:
    thread = [
        {
            "role": "user",
            "content": "how to play against yogoslav attack against sicilian dragon after 9. Bc4",
        },
        {"role": "assistant", "content": "Ideas for Black..."},
        {"role": "user", "content": "what happens after 9...Nxd4 10. Bxd4"},
    ]
    effective, anchored = enrich_search_query_from_conversation(
        thread[-1]["content"], thread
    )
    assert anchored
    assert "yogoslav" in effective.lower()
    assert "9...Nxd4" in effective


def test_search_uses_conversation_anchor() -> None:
    thread = [
        {
            "role": "user",
            "content": "how to play against yogoslav attack against sicilian dragon after 9. Bc4",
        },
        {"role": "user", "content": "what happens after 9...Nxd4 10. Bxd4"},
    ]
    r = search(thread[-1]["content"], top_k=3, conversation_messages=thread)
    assert r.conversation_anchored
    assert not r.anchoring_required
    assert r.hits
