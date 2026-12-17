"""The data contract.

Every system takes an Issue and returns a TriageResult. Because they all share
this shape, one evaluate.py can score every experiment the same way.
"""

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

# The issue types we classify. In astral-sh/uv, "documentation" (21 issues) was too
# rare to score, so issues with it, with no type label, or with two types get label=None.
Label = Literal["bug", "question", "enhancement"]
LABELS: tuple[str, ...] = ("bug", "question", "enhancement")

# The fixed checklist for "missing information": what uv's maintainers actually ask for
# in their first reply (environment 59, verbose logs 56, reproduction 51, version 40 of
# 393 first replies that asked something). Nobody asked for "expected behavior", so it's out.
MissingField = Literal[
    "version",
    "reproduction_steps",
    "error_output",
    "environment",
]


class Issue(BaseModel):
    """What a system is allowed to see: only what existed when the issue was opened.

    Never add labels, comments, state or closing info here. Those are the answers,
    and they live in GoldLabel.
    """

    number: int
    title: str
    body: str = ""
    created_at: datetime


class Evidence(BaseModel):
    """One thing a system looked at that supports its answer."""

    source: Literal["issue", "docs", "release"]
    ref: str  # "#1234", a docs path, or a release tag
    snippet: str = ""


class TriageResult(BaseModel):
    """What every system returns."""

    label: Label
    duplicate_of: int | None = None  # one earlier issue number, or None. Never "maybe".
    missing: list[MissingField] = Field(default_factory=list)
    reply: str = ""
    evidence: list[Evidence] = Field(default_factory=list)


class GoldLabel(BaseModel):
    """What the maintainers actually did. Systems never see this."""

    number: int
    label: Label | None = None  # None: not exactly one of LABELS, so the label metric skips it
    duplicate_of: int | None = None
    missing: list[MissingField] = Field(default_factory=list)
    split: Literal["dev", "test"]
    # Why this answer might be wrong, for hand-checking (see triage/gold.py)
    flags: list[str] = Field(default_factory=list)
    hand_checked: bool = False


class Release(BaseModel):
    """One release, for search_releases."""

    tag: str
    name: str = ""
    body: str = ""
    published_at: datetime


class RunRecord(BaseModel):
    """One line of results/runs/<system>_<split>.jsonl: one system on one issue."""

    system: str
    issue_number: int
    result: TriageResult | None = None  # None if the system crashed on this issue
    error: str | None = None
    latency_s: float = 0.0
    llm_calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    tool_calls: int = 0  # from Experiment 2 on
    trace: list[dict[str, Any]] = Field(default_factory=list)  # the agent's steps, in order
