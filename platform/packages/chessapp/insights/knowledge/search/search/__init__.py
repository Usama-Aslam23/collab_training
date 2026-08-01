"""Retrieve opening theory variations from the parsed index (RAG retrieval layer)."""

from .embeddings import EmbeddingStore, embed_query
from .retriever import VariationIndex, format_hit_for_agent, search

__all__ = [
    "VariationIndex",
    "EmbeddingStore",
    "embed_query",
    "search",
    "format_hit_for_agent",
]
