import pytest
from pydantic import ValidationError

from triage.llm import DiskCache
from triage.schema import Issue, TriageResult


def test_issue_cannot_carry_the_answers():
    """Leakage guard: what a system sees must not include labels, comments or closing info."""
    answers = {"labels", "comments", "state", "state_reason", "closed_at"}
    assert not answers & set(Issue.model_fields)


def test_triage_result_accepts_valid_output():
    result = TriageResult(label="bug", duplicate_of=1284, missing=["version"], reply="Thanks!")
    assert result.duplicate_of == 1284


def test_triage_result_rejects_unknown_missing_field():
    with pytest.raises(ValidationError):
        TriageResult(label="bug", missing=["horoscope"])


def test_disk_cache_round_trip(tmp_path):
    cache = DiskCache(tmp_path)
    request = {"model": "m", "messages": [{"role": "user", "content": "hi"}]}

    assert cache.get(request) is None
    cache.set(request, {"text": "hello"})
    assert cache.get(request) == {"text": "hello"}

    # The same request with its keys in a different order hits the same entry.
    reordered = {"messages": request["messages"], "model": "m"}
    assert cache.get(reordered) == {"text": "hello"}
