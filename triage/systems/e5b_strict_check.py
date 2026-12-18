"""Experiment 5b: strict duplicate verification. E5 with a stricter check; nothing else changes.

E5's check halved wrong duplicate replies, but it still agreed with the agent on 48% of the
dev issues that aren't duplicates. Three stricter checks, each changing one thing about E5's:

- reason_first: before its verdict, the model writes each issue's specific problem in one
  sentence (fields in the JSON answer, so it has to commit to them first).
- thinking: E5's check exactly, with the model's thinking turned on.
- unsure_is_no: E5's check, but "true" only when it's confident one fix would close both.

They were compared on the dev subset with a rule fixed before running them: keep at least
E5's 12 of 15 right duplicates, then fewest wrong duplicate replies. On the 115 duplicates
E4 named there (E5: 12 right kept, 56 wrong replies):

  reason_first   15 right kept, 45 wrong replies   ~1,000 tokens, 3 s a check   <- winner
  thinking       14 right kept, 59 wrong replies   ~1,600 tokens, 21 s; 5 gave no verdict
  unsure_is_no    9 right kept, 25 wrong replies   (loses too many right ones)
"""

import json
from typing import Any

from triage.llm import complete
from triage.schema import Issue, TriageResult
from triage.systems import e5_check_duplicate
from triage.systems.e5_check_duplicate import CHECK_SCHEMA, CHECK_SYSTEM, pair_text

TASK = """You check a triage bot's work on GitHub issues for uv, a Python package and project manager.
The bot says a new issue is a duplicate of an earlier one. Decide if it really is."""

REASON_FIRST_SYSTEM = f"""{TASK}

It is a duplicate only if both issues report the same problem or ask for the same thing, so that
fixing or adding one would settle the other. Issues about the same command, feature or error
message are often still different problems. First write the specific problem or request of the
new issue and of the earlier issue, one short sentence each. Then answer same_problem, true or false."""

REASON_FIRST_SCHEMA = {
    "type": "object",
    "properties": {
        "new_issue": {"type": "string"},
        "earlier_issue": {"type": "string"},
        "same_problem": {"type": "boolean"},
    },
    "required": ["new_issue", "earlier_issue", "same_problem"],
}

UNSURE_IS_NO_SYSTEM = f"""{TASK}

Answer true only if you are confident that one fix, or one new feature, would close both issues.
Sharing a command, a feature, a platform or an error message is not enough: if you can't tell
that the cause or the request is the same, answer false. Answer with JSON: same_problem, true or false."""


def ask(system: str, schema: dict[str, Any], issue: Issue, earlier: dict, **settings: Any) -> bool:
    response = complete(
        messages=[{"role": "system", "content": system}, {"role": "user", "content": pair_text(issue, earlier)}],
        response_format={"type": "json_schema", "json_schema": {"name": "check", "schema": schema}},
        temperature=0,
        **settings,
    )
    return bool(json.loads(response["choices"][0]["message"]["content"])["same_problem"])


CHECKS = {
    "reason_first": lambda issue, earlier: ask(
        REASON_FIRST_SYSTEM, REASON_FIRST_SCHEMA, issue, earlier, reasoning_effort="none", max_tokens=200
    ),
    "thinking": lambda issue, earlier: ask(CHECK_SYSTEM, CHECK_SCHEMA, issue, earlier, max_tokens=2048),
    "unsure_is_no": lambda issue, earlier: ask(
        UNSURE_IS_NO_SYSTEM, CHECK_SCHEMA, issue, earlier, reasoning_effort="none", max_tokens=20
    ),
}

VARIANT = "reason_first"


def triage(issue: Issue) -> TriageResult:
    return e5_check_duplicate.triage(issue, check=CHECKS[VARIANT])
