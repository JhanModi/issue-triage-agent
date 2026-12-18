"""Experiment 4: termination. Experiment 2's agent, but it can't run out of calls without answering.

Why: E2 gave no answer on 13% of dev issues. Almost all of those spent every one of their
8 model calls searching and never called submit_triage. (E3's extra tool made it 28%.)

The one change: if the agent hasn't answered after 7 calls, the 8th call can't search. It
has to answer, in a JSON schema that only allows a valid triage, the same mechanism as
Experiment 1. The budget stays 8 calls, and steps 1-7 are exactly E2's.
"""

from triage.schema import Issue, TriageResult
from triage.systems.e2_agent import SUBMIT_TOOL, run_agent
from triage.tools import SEARCH_ISSUES_TOOL


def triage(issue: Issue) -> TriageResult:
    return run_agent(issue, [SEARCH_ISSUES_TOOL, SUBMIT_TOOL], force_answer=True)
