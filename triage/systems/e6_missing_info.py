"""Experiment 6: over-asking. E5b's triage, with the missing-info decision fixed afterwards.

Why: E5b asks the author for more information on 444 of 1,270 dev issues, where maintainers
asked on 182, and only 11% of what it asks for matches. Forced answers ask on 85% of the
issues that reach them (nearly always for reproduction steps), and the agent's own answers
are no better (9% right). Questions and feature requests almost never need more.

Three fixes, each run after E5b's answer so the agent's steps stay exactly E5b's:

- bugs_only: a rule in code. Only an issue labelled bug can be missing information.
- separate: a separate call decides missing info from the issue alone. It first notes what
  the issue already gives (version, steps, error, environment), then what a maintainer would
  have to ask for. It replaces the agent's list.
- check_asks: when the agent asks for something, a check call quotes what the issue already
  says about each thing asked for and keeps it only if it's really needed. It can only remove.

They were compared on full dev (the subset has only 36 issues where maintainers asked) with a
rule fixed before running them: highest missing-info F1; ties go to fewer model calls.

                 F1 [95% CI]          asks on   asks right   model calls
    e5b (none)   0.142 [0.107, 0.180]   444      49 of 465        0
    bugs_only    0.160 [0.118, 0.199]   341      46 of 353        0
    check_asks   0.121 [0.078, 0.164]   176      25 of 190      444
    separate     0.067 [0.043, 0.094]   173      25 of 520    1,270

bugs_only wins. check_asks dropped right and wrong asks at about the same rate (49% vs 60%),
so it couldn't tell them apart. separate asked for all four fields on 101 issues: it treated
anything the issue didn't state as missing.
"""

import json
from typing import Any, get_args

from triage.llm import complete
from triage.meter import meter
from triage.schema import Issue, MissingField, TriageResult
from triage.systems import e5b_strict_check
from triage.systems.e1_workflow import INTRO, MISSING_GUIDE, render_issue, reply

FIELDS = list(get_args(MissingField))
FIELD_GUIDE = MISSING_GUIDE.split("\n", 1)[1]  # the four field definitions, as the agent saw them

SEPARATE_SYSTEM = f"""{INTRO}
A maintainer reads a new issue and decides whether they must ask the author for more before they
can act. Usually they don't.

First write what the issue already gives for each of these, quoting a few words, or null if it
gives nothing: uv_version; steps (commands or an example that reproduce the problem); error (the
error message or logs); environment (operating system or Python version). Then write ask_for:
what a maintainer would have to ask the author for before they could act. Usually empty.
{FIELD_GUIDE}"""

SEPARATE_SCHEMA = {
    "type": "object",
    "properties": {
        **{k: {"type": ["string", "null"]} for k in ("uv_version", "steps", "error", "environment")},
        "ask_for": {"type": "array", "items": {"enum": FIELDS}},
    },
    "required": ["uv_version", "steps", "error", "environment", "ask_for"],
}

CHECK_ASKS_SYSTEM = f"""{INTRO}
A triage bot wants to ask the author of a new issue for more information before a maintainer can
act. Check each thing it wants to ask for. For each one, first quote what the issue already says
about it (a few words), or "nothing". Then answer needed: true only if the issue really lacks it
and a maintainer couldn't act without it. Maintainers rarely need to ask.
{FIELD_GUIDE}"""


def ask_json(system: str, user: str, schema: dict[str, Any], max_tokens: int) -> dict[str, Any]:
    response = complete(
        messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
        response_format={"type": "json_schema", "json_schema": {"name": "missing", "schema": schema}},
        reasoning_effort="none",
        temperature=0,
        max_tokens=max_tokens,
    )
    return json.loads(response["choices"][0]["message"]["content"])


def bugs_only(issue: Issue, answer: TriageResult) -> list[str]:
    return list(answer.missing) if answer.label == "bug" else []


def separate(issue: Issue, answer: TriageResult) -> list[str]:
    user = f"Label: {answer.label}\n\n{render_issue(issue)}"
    asked = ask_json(SEPARATE_SYSTEM, user, SEPARATE_SCHEMA, max_tokens=300)["ask_for"]
    return [f for f in FIELDS if f in asked]


def check_asks(issue: Issue, answer: TriageResult) -> list[str]:
    if not answer.missing:
        return []
    item = {
        "type": "object",
        "properties": {"given": {"type": "string"}, "needed": {"type": "boolean"}},
        "required": ["given", "needed"],
    }
    schema = {"type": "object", "properties": {f: item for f in answer.missing}, "required": list(answer.missing)}
    user = f"The bot wants to ask for: {', '.join(answer.missing)}\n\n{render_issue(issue)}"
    verdicts = ask_json(CHECK_ASKS_SYSTEM, user, schema, max_tokens=60 * len(answer.missing) + 40)
    return [f for f in answer.missing if verdicts[f]["needed"]]


MISSING = {"bugs_only": bugs_only, "separate": separate, "check_asks": check_asks}

VARIANT = "bugs_only"  # picked on dev by the rule above


def triage(issue: Issue) -> TriageResult:
    answer = e5b_strict_check.triage(issue)
    missing = MISSING[VARIANT](issue, answer)
    meter.trace.append({"tool": "missing_info", "before": list(answer.missing), "after": missing})
    if missing != list(answer.missing):
        answer.missing = missing
        answer.reply = reply(answer)
    return answer
