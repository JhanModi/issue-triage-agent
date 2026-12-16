"""Experiment 0: the floor. No LLM, no tools.

Always predicts the most common label in the dev set, no duplicate, nothing
missing, an empty reply. Every real system has to beat this. Running it end to
end also proves the harness works before you spend anything on API calls.
"""

from collections import Counter
from functools import cache

from triage.data import load_gold
from triage.schema import Issue, TriageResult


@cache
def most_common_label() -> str:
    """Learned from the dev split only, like any training statistic. Never from test."""
    labels = [g.label for g in load_gold("dev") if g.label]
    return Counter(labels).most_common(1)[0][0]


def triage(issue: Issue) -> TriageResult:
    return TriageResult(label=most_common_label())
