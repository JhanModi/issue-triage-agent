"""Experiment 1: a fixed workflow. Your code decides every step; the LLM fills in blanks.

  1. Search earlier issues with the title (always the top 5, always once).
  2. One LLM call with structured output: the label, which of the 5 candidates
     (if any) is a duplicate, and the missing fields.
  3. Fill a reply template from step 2. No LLM writes the reply.

A BM25 score cutoff alone was tried first for duplicates: on dev it was right
less than 4% of the time at every cutoff, so the LLM judges the candidates.

Research question: how far does a plain workflow get with no autonomous decisions?
"""

from typing import Any, get_args

from triage.llm import complete
from triage.schema import LABELS, Evidence, Issue, MissingField, TriageResult
from triage.tools import search_issues

N_CANDIDATES = 5  # recall@5 of the true duplicate with title queries on dev: 0.33
MAX_BODY_CHARS = 6000  # keeps the prompt well inside Ollama's context window

INTRO = "You triage new GitHub issues for uv, a Python package and project manager written in Rust."

# Shared with Experiment 2, so both systems get the same instructions for these fields.
LABEL_GUIDE = """- label: exactly one of
  - "bug": uv does something wrong: a crash, an error it should not raise, a wrong result, or a regression.
  - "question": the author asks how to do something or why uv behaves a certain way, without reporting a defect.
  - "enhancement": a request for a new feature or a change to how uv works."""

MISSING_GUIDE = """- missing: what a maintainer would have to ask the author for before they could act. Usually empty.
  - "version": the uv version is not given and it matters
  - "reproduction_steps": no commands or example that reproduce the problem
  - "error_output": an error is mentioned but its full message or logs are not included
  - "environment": the operating system or Python version matters but is not given"""

SYSTEM = f"""{INTRO}

Answer with JSON:
{LABEL_GUIDE}
- duplicate_of: the number of one earlier issue listed below that reports the same problem or asks for
  the same thing, or null. Similar is not enough. Most issues are not duplicates.
{MISSING_GUIDE}"""

ASK = {
    "version": "the output of `uv --version`",
    "reproduction_steps": "the exact commands that reproduce this",
    "error_output": "the full error output (running with `-v` helps)",
    "environment": "your operating system and Python version",
}


def triage(issue: Issue) -> TriageResult:
    candidates = search_issues(issue.title, before=issue.created_at, k=N_CANDIDATES)
    response = complete(
        messages=[
            {"role": "system", "content": SYSTEM},
            {"role": "user", "content": render(issue, candidates)},
        ],
        response_format={
            "type": "json_schema",
            "json_schema": {"name": "triage", "schema": output_schema(candidates)},
        },
        reasoning_effort="none",  # thinking off; whether it helps is its own experiment
        temperature=0,
        max_tokens=100,
    )
    answer = TriageResult.model_validate_json(response["choices"][0]["message"]["content"])
    titles = {c["number"]: c["title"] for c in candidates}
    if answer.duplicate_of is not None:
        answer.evidence = [
            Evidence(source="issue", ref=f"#{answer.duplicate_of}", snippet=titles[answer.duplicate_of])
        ]
    answer.reply = reply(answer)
    return answer


def render_issue(issue: Issue) -> str:
    """The new issue as the model sees it: title, then the body, cut at MAX_BODY_CHARS."""
    body = issue.body[:MAX_BODY_CHARS] + ("\n[truncated]" if len(issue.body) > MAX_BODY_CHARS else "")
    return f"New issue: {issue.title}\n\n{body or '(no description)'}"


def format_issues(hits: list[dict[str, Any]]) -> str:
    """Search hits as numbered lines: number, date, title, then the start of the body."""
    lines = []
    for c in hits:
        snippet = " ".join(c["snippet"].split())
        lines.append(f"#{c['number']} ({c['created_at'][:10]}) {c['title']}\n    {snippet}")
    return "\n".join(lines) or "(none found)"


def render(issue: Issue, candidates: list[dict[str, Any]]) -> str:
    return f"{render_issue(issue)}\n\nEarlier issues:\n{format_issues(candidates)}"


def output_schema(candidates: list[dict[str, Any]]) -> dict[str, Any]:
    """duplicate_of can only be one of this issue's candidates or null, so it can't invent a number."""
    return {
        "type": "object",
        "properties": {
            "label": {"enum": list(LABELS)},
            "duplicate_of": {"enum": [c["number"] for c in candidates] + [None]},
            "missing": {"type": "array", "items": {"enum": list(get_args(MissingField))}},
        },
        "required": ["label", "duplicate_of", "missing"],
    }


def reply(answer: TriageResult) -> str:
    if answer.duplicate_of is not None:
        return (
            f"Thanks for the report! This looks like a duplicate of #{answer.duplicate_of}, "
            "so let's continue there."
        )
    if answer.missing:
        asks = [ASK[m] for m in answer.missing]
        joined = asks[0] if len(asks) == 1 else ", ".join(asks[:-1]) + " and " + asks[-1]
        return f"Thanks for opening this! Could you share {joined}?"
    return "Thanks for opening this! We'll take a look."
