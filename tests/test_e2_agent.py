"""The agent loop (E2, E3 with get_issue, E4 with a forced answer) with a scripted fake model: no Ollama calls."""

import json
from datetime import datetime, timezone

import pytest

from triage import tools
from triage.meter import meter
from triage.schema import Issue
from triage.systems import e2_agent, e3_tools, e4_force_answer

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


def test_get_issue_only_returns_earlier_issues(monkeypatch):
    docs = {
        7: {"number": 7, "title": "old", "body": "x" * 2000, "created_at": "2025-01-01T00:00:00Z"},
        200: {"number": 200, "title": "later", "body": "", "created_at": "2026-06-01T00:00:00Z"},
    }
    monkeypatch.setattr(tools, "_issues_by_number", lambda: docs)
    found = tools.get_issue(7, before=ISSUE.created_at)
    assert found["title"] == "old" and found["body"].endswith("[truncated]")
    assert tools.get_issue(200, before=ISSUE.created_at) is None  # opened later: hidden
    assert tools.get_issue(999, before=ISSUE.created_at) is None


def test_an_opened_issue_can_be_named_as_a_duplicate(monkeypatch):
    script(
        monkeypatch,
        {"content": "", "tool_calls": [call("get_issue", number=7)]},
        {"content": "", "tool_calls": [call("submit_triage", label="bug", duplicate_of=7, missing=[])]},
    )
    old = {"number": 7, "title": "old", "created_at": "2025-01-01T00:00:00Z", "body": "same"}
    monkeypatch.setattr(e2_agent, "get_issue", lambda number, before: old)
    result = e3_tools.triage(ISSUE)
    assert result.duplicate_of == 7
    assert meter.tool_calls == 1


def test_e2_is_not_offered_get_issue(monkeypatch):
    script(
        monkeypatch,
        {"content": "", "tool_calls": [call("get_issue", number=7)]},
        {"content": "", "tool_calls": [call("submit_triage", label="bug", duplicate_of=None, missing=[])]},
    )
    e2_agent.triage(ISSUE)
    assert meter.trace[0]["error"] == "unknown tool"


def test_e4_answers_on_its_last_call(monkeypatch):
    searching = {"content": "", "tool_calls": [call("search_issues", query="uv sync")]}
    final = {"content": json.dumps({"label": "question", "duplicate_of": 42, "missing": []})}
    requests = []
    replies = iter([searching] * (e2_agent.MAX_STEPS - 1) + [final])

    def fake_complete(**request):
        requests.append(request)
        return {"choices": [{"message": next(replies)}]}

    script(monkeypatch)
    monkeypatch.setattr(e2_agent, "complete", fake_complete)
    result = e4_force_answer.triage(ISSUE)
    assert (result.label, result.duplicate_of) == ("question", 42)
    assert len(requests) == e2_agent.MAX_STEPS  # the budget doesn't grow
    assert "tools" not in requests[-1] and "response_format" in requests[-1]
    schema = requests[-1]["response_format"]["json_schema"]["schema"]
    assert schema["properties"]["duplicate_of"]["enum"] == [42, None]  # only issues it saw
    assert meter.trace[-1]["tool"] == "final_answer"
