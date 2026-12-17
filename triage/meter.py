"""Counts what triaging one issue used: LLM calls, tokens and tool calls, plus a trace of the tool calls.

evaluate.py resets it before each issue and reads it after, so systems don't
have to report anything themselves. llm.complete() counts the LLM side; count
each tool call with `meter.tool_calls += 1` where your agent runs a tool, and append a
short record of it to `meter.trace` so you can read what the agent did.
"""

from dataclasses import dataclass, field
from typing import Any


@dataclass
class Meter:
    llm_calls: int = 0
    cached_calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    tool_calls: int = 0
    trace: list[dict[str, Any]] = field(default_factory=list)

    def reset(self) -> None:
        self.__init__()


meter = Meter()
