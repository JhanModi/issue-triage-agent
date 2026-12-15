"""Experiment 0: the floor. No LLM, no tools.

Always predicts the most common label in the dev set, no duplicate, nothing
missing, an empty reply. Every real system has to beat this. Running it end to
end also proves the harness works before you spend anything on API calls.
"""

from triage.schema import Issue, TriageResult


def triage(issue: Issue) -> TriageResult:
    # TODO: return the most common label in the dev split of gold.jsonl.
    # Work it out once, not once per issue.
    raise NotImplementedError
