"""The agent loop with a scripted fake model: no Ollama calls."""

import json
from datetime import datetime, timezone

import pytest

from triage.meter import meter
from triage.schema import Issue
from triage.systems import e2_agent

ISSUE = Issue(number=100, title="uv sync fails", body="error: lockfile", created_at=datetime(2026, 1, 1, tzinfo=timezone.utc))
HITS = [{"number": 42, "title": "uv sync fails on lockfile", "snippet": "same error", "created_at": "2025-05-01T00:00:00Z", "score": 9.0}]


def call(name, **args):
    return {"id": f"call_{name}", "type": "function", "function": {"name": name, "arguments": json.dumps(args)}}


def script(monkeypatch, *messages):
    """The fake model returns these assistant messages in order."""
    replies = iter(messages)
    monkeypatch.setattr(e2_agent, "complete", lambda **_: {"choices": [{"message": next(replies)}]})
    monkeypatch.setattr(e2_agent, "search_issues", lambda query, before, k: HITS)
    meter.reset()


def test_search_then_submit(monkeypatch):
    script(
        monkeypatch,
        {"content": "", "tool_calls": [call("search_issues", query="uv sync lockfile")]},
        {"content": "", "tool_calls": [call("submit_triage", label="bug", duplicate_of=42, missing=[])]},
    )
    result = e2_agent.triage(ISSUE)
    assert (result.label, result.duplicate_of) == ("bug", 42)
    assert "#42" in result.reply
    assert meter.tool_calls == 1
    assert [step["tool"] for step in meter.trace] == ["search_issues", "submit_triage"]


def test_a_duplicate_it_never_saw_is_sent_back(monkeypatch):
    script(
        monkeypatch,
        {"content": "", "tool_calls": [call("submit_triage", label="bug", duplicate_of=7, missing=[])]},
        {"content": "", "tool_calls": [call("submit_triage", label="bug", duplicate_of=None, missing=[])]},
    )
    result = e2_agent.triage(ISSUE)
    assert result.duplicate_of is None
    assert "not in your search results" in meter.trace[0]["error"]


def test_gives_up_after_max_steps(monkeypatch):
    script(monkeypatch, *[{"content": "thinking..."}] * e2_agent.MAX_STEPS)
    with pytest.raises(RuntimeError):
        e2_agent.triage(ISSUE)
