from datetime import datetime, timezone

from triage.retrieval import SearchIndex

DOCS = [
    {"id": 1, "text": "uv sync fails with a lockfile error", "created_at": "2025-01-01T00:00:00Z"},
    {"id": 2, "text": "add support for dependency groups", "created_at": "2025-02-01T00:00:00Z"},
    {"id": 3, "text": "lockfile error again after uv sync", "created_at": "2025-03-01T00:00:00Z"},
]


def test_matching_docs_rank_first_and_non_matching_are_dropped():
    hits = SearchIndex(DOCS).search("lockfile error", k=5)
    assert [doc["id"] for doc, _ in hits] == [1, 3] or [doc["id"] for doc, _ in hits] == [3, 1]
    assert all(score > 0 for _, score in hits)


def test_before_hides_docs_from_the_future():
    before = datetime(2025, 2, 15, tzinfo=timezone.utc)
    hits = SearchIndex(DOCS).search("lockfile error", k=5, before=before)
    assert [doc["id"] for doc, _ in hits] == [1]
