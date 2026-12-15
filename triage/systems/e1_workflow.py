"""Experiment 1: a fixed workflow. Your code decides every step; the LLM fills in blanks.

  1. One LLM call with structured output: the label and the missing fields.
  2. tools.search_issues() with the title and body: if the top hit scores above
     a threshold (tuned on dev), call it the duplicate.
  3. Fill a reply template from steps 1 and 2.

Research question: how far does a plain workflow get with no autonomous decisions?
"""

from triage.schema import Issue, TriageResult


def triage(issue: Issue) -> TriageResult:
    raise NotImplementedError
