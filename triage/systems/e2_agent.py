"""Experiment 2: your first agent, written by hand. No framework.

The loop, in plain words:
  1. Send the issue, the tool definitions and the instructions.
  2. If the model asks for tools, run them, add the results to the
     conversation, and go back to 1.
  3. If it answers, parse the answer into a TriageResult and stop.
  4. Stop anyway after MAX_STEPS (a guardrail you'll study in Experiment 4).

Log every step: tool name, arguments, size of the result. Those logs become
your agent metrics: steps per issue, failed tool calls, % of issues finished.

Research question: does letting the model choose its tools beat the fixed workflow?
"""

from triage.schema import Issue, TriageResult

MAX_STEPS = 8


def triage(issue: Issue) -> TriageResult:
    raise NotImplementedError
