"""Experiment 2: an agent, written by hand. No framework.

Same model, same search and the same instructions for label and missing info as
Experiment 1. One thing changes: the model decides what to search for, how many
times, and when it has seen enough.

The loop:
  1. Send the instructions, the issue and two tools: search_issues and submit_triage.
  2. If the model calls search_issues, run it and add the results to the conversation.
  3. If it calls submit_triage with a valid answer, stop. If the answer is invalid
     (say, a duplicate it never saw in a search), send the error back and go on.
  4. Give up after MAX_STEPS model calls. That counts as an error.

Every tool call is recorded in meter.trace, saved with each prediction.

Research question: does letting the model choose its searches beat the fixed workflow?
"""

import json
from typing import Any, get_args

from pydantic import ValidationError

from triage.llm import complete
from triage.meter import meter
from triage.schema import LABELS, Evidence, Issue, MissingField, TriageResult
from triage.systems.e1_workflow import (
    INTRO,
    LABEL_GUIDE,
    MISSING_GUIDE,
    format_issues,
    render_issue,
    reply,
)
from triage.tools import SEARCH_ISSUES_TOOL, search_issues

MAX_STEPS = 8  # model calls per issue

SYSTEM = f"""{INTRO}

First look for an earlier issue that reports the same problem or asks for the same thing. Call
search_issues, and if nothing matches, search again with different words: an error message, a
command, a feature name. When you have seen enough, call submit_triage with:
{LABEL_GUIDE}
- duplicate_of: the number of an earlier issue from your search results that reports the same problem
  or asks for the same thing, or null. Similar is not enough. Most issues are not duplicates.
{MISSING_GUIDE}"""

SUBMIT_TOOL = {
    "type": "function",
    "function": {
        "name": "submit_triage",
        "description": "Submit your final triage of the new issue. Call it once, at the end.",
        "parameters": {
            "type": "object",
            "properties": {
                "label": {"type": "string", "enum": list(LABELS)},
                "duplicate_of": {
                    "type": ["integer", "null"],
                    "description": "An issue number from your search results, or null",
                },
                "missing": {
                    "type": "array",
                    "items": {"type": "string", "enum": list(get_args(MissingField))},
                },
            },
            "required": ["label", "duplicate_of", "missing"],
        },
    },
}

NUDGE = "Call search_issues to search, or submit_triage to answer."


def triage(issue: Issue) -> TriageResult:
    messages: list[dict[str, Any]] = [
        {"role": "system", "content": SYSTEM},
        {"role": "user", "content": render_issue(issue)},
    ]
    seen: dict[int, str] = {}  # every issue a search returned: number -> title

    for _ in range(MAX_STEPS):
        message = complete(
            messages=messages,
            tools=[SEARCH_ISSUES_TOOL, SUBMIT_TOOL],
            reasoning_effort="none",  # same as Experiment 1
            temperature=0,
            max_tokens=300,
        )["choices"][0]["message"]
        calls = message.get("tool_calls") or []
        messages.append({"role": "assistant", "content": message.get("content") or ""})

        if not calls:  # it answered in text: remind it how to finish
            meter.trace.append({"tool": None, "text": (message.get("content") or "")[:200]})
            messages.append({"role": "user", "content": NUDGE})
            continue

        messages[-1]["tool_calls"] = calls
        for call in calls:
            outcome = run_tool(call, issue, seen)
            if isinstance(outcome, TriageResult):
                return outcome
            messages.append({"role": "tool", "tool_call_id": call["id"], "content": outcome})

    raise RuntimeError(f"no valid submit_triage after {MAX_STEPS} steps")


def run_tool(call: dict[str, Any], issue: Issue, seen: dict[int, str]) -> TriageResult | str:
    """Run one tool call: the final answer for a valid submit, otherwise the text the model sees next."""
    name = call["function"]["name"]
    try:
        args = json.loads(call["function"]["arguments"] or "{}")
    except json.JSONDecodeError:
        meter.trace.append({"tool": name, "error": "arguments not valid JSON"})
        return "Error: the arguments were not valid JSON."

    if name == "search_issues":
        meter.tool_calls += 1  # counts searches; submit_triage is the answer, not a lookup
        query = str(args.get("query", ""))
        hits = search_issues(query, before=issue.created_at, k=5)
        seen.update({h["number"]: h["title"] for h in hits})
        meter.trace.append({"tool": name, "query": query, "hits": [h["number"] for h in hits]})
        return format_issues(hits)

    if name == "submit_triage":
        outcome = submit(args, seen)
        error = outcome if isinstance(outcome, str) else None
        meter.trace.append({"tool": name, "args": args, "error": error})
        return outcome

    meter.trace.append({"tool": name, "error": "unknown tool"})
    return f"Error: there is no tool called {name}."


def submit(args: dict[str, Any], seen: dict[int, str]) -> TriageResult | str:
    try:
        answer = TriageResult(
            label=args.get("label"),
            duplicate_of=args.get("duplicate_of"),
            missing=args.get("missing") or [],
        )
    except ValidationError as e:
        first = e.errors()[0]
        field = ".".join(str(part) for part in first["loc"])
        return f"Error in {field}: {first['msg']}. Fix it and call submit_triage again."

    if answer.duplicate_of is not None:
        if answer.duplicate_of not in seen:
            return (
                f"Error: #{answer.duplicate_of} was not in your search results. "
                "Search for it, or use null."
            )
        answer.evidence = [
            Evidence(source="issue", ref=f"#{answer.duplicate_of}", snippet=seen[answer.duplicate_of])
        ]
    answer.reply = reply(answer)
    return answer
