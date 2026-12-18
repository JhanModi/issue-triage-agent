"""Every system is one function: triage(issue: Issue) -> TriageResult.

Register each new experiment here so evaluate.py and scripts/run_experiment.py
can find it by name.
"""

from collections.abc import Callable

from triage.schema import Issue, TriageResult
from triage.systems import e0_floor, e1_workflow, e2_agent, e3_tools, e4_force_answer

TriageFn = Callable[[Issue], TriageResult]

SYSTEMS: dict[str, TriageFn] = {
    "e0_floor": e0_floor.triage,
    "e1_workflow": e1_workflow.triage,
    "e2_agent": e2_agent.triage,
    "e3_tools": e3_tools.triage,
    "e4_force_answer": e4_force_answer.triage,
}
