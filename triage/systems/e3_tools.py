"""Experiment 3: tool engineering. Experiment 2's agent with one more tool, get_issue.

Why this tool: on 106 of 1,270 dev issues the E2 agent searched for an issue number
("#7575"), half the time one the new issue mentions and half the time one from its own
results whose 300-character snippet wasn't enough. Keyword search can't look up a number.

Everything else is unchanged: same model, instructions, loop, step limit and checks.
An issue opened with get_issue counts as seen, so it can be named as a duplicate.
"""

from triage.schema import Issue, TriageResult
from triage.systems.e2_agent import SUBMIT_TOOL, run_agent
from triage.tools import GET_ISSUE_TOOL, SEARCH_ISSUES_TOOL


def triage(issue: Issue) -> TriageResult:
    return run_agent(issue, [SEARCH_ISSUES_TOOL, GET_ISSUE_TOOL, SUBMIT_TOOL])
