"""Search indexes behind the tools. Port your RAG project's retrieval code here.

Suggested order, one change at a time (the later steps are Experiment 3 variants):
  1. BM25 only. Strong on issue titles, error messages and stack traces.
  2. Hybrid: BM25 + embeddings.
  3. Hybrid + reranker.

A few thousand issues fit in memory: numpy or FAISS, no vector database server.
"""

from datetime import datetime
from typing import Any


class SearchIndex:
    """An in-memory index over documents (past issues, release notes or docs passages)."""

    def __init__(self, docs: list[dict[str, Any]]) -> None:
        """docs: dicts with at least "id", "text" and "created_at"."""
        raise NotImplementedError

    def search(
        self, query: str, k: int = 5, before: datetime | None = None
    ) -> list[tuple[dict[str, Any], float]]:
        """Top-k (doc, score) pairs. If `before` is set, skip docs created at or after it."""
        raise NotImplementedError
