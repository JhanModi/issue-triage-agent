"""Experiment 5: verification. Experiment 4's agent, plus a check on every duplicate it names.

Why: E4 names a duplicate on 395 of 1,270 dev issues and only 15 are right, so 380 people
would be told their issue is a duplicate when it isn't. The agent picks from 300-character
snippets, and "looks similar" is enough for it.

The one change: when the agent names a duplicate, a separate model call reads both issues
in full (the earlier one's first 1,500 characters) and answers one question in JSON: is it
the same problem? If not, the duplicate is dropped and the label and missing info are kept.
Everything before that check is exactly E4.
"""

import json
from collections.abc import Callable

from triage.llm import complete
from triage.meter import meter
from triage.schema import Issue, TriageResult
from triage.systems import e4_force_answer
from triage.systems.e1_workflow import reply, render_issue
from triage.tools import get_issue

CHECK_SYSTEM = """You check a triage bot's work on GitHub issues for uv, a Python package and project manager.
The bot says a new issue is a duplicate of an earlier one. Decide if it really is.

It is a duplicate only if both issues report the same problem or ask for the same thing, so that
fixing or adding one would settle the other. Issues about the same command, feature or error
message are often still different problems. Answer with JSON: same_problem, true or false."""

CHECK_SCHEMA = {
    "type": "object",
    "properties": {"same_problem": {"type": "boolean"}},
    "required": ["same_problem"],
}


def triage(issue: Issue, check: Callable[[Issue, dict], bool] | None = None) -> TriageResult:
    """`check` swaps in another check (Experiment 5b tries stricter ones); everything else stays."""
    check = check or same_problem
    answer = e4_force_answer.triage(issue)
    if answer.duplicate_of is None:
        return answer
    number = answer.duplicate_of
    earlier = get_issue(number, before=issue.created_at)
    same = earlier is not None and check(issue, earlier)
    meter.trace.append({"tool": "check_duplicate", "number": number, "same": same})
    if not same:
        answer.duplicate_of, answer.evidence = None, []
        answer.reply = reply(answer)
    return answer


def pair_text(issue: Issue, earlier: dict) -> str:
    """Both issues as the check sees them: the new one, then the earlier one."""
    return (
        f"{render_issue(issue)}\n\n---\n\n"
        f"Earlier issue #{earlier['number']} ({earlier['created_at'][:10]}): {earlier['title']}\n\n"
        f"{earlier['body'] or '(no description)'}"
    )


def same_problem(issue: Issue, earlier: dict) -> bool:
    response = complete(
        messages=[
            {"role": "system", "content": CHECK_SYSTEM},
            {"role": "user", "content": pair_text(issue, earlier)},
        ],
        response_format={"type": "json_schema", "json_schema": {"name": "check", "schema": CHECK_SCHEMA}},
        reasoning_effort="none",
        temperature=0,
        max_tokens=20,
    )
    return bool(json.loads(response["choices"][0]["message"]["content"])["same_problem"])
