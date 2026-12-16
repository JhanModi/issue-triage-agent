"""Counts what triaging one issue used: LLM calls, tokens and tool calls.

evaluate.py resets it before each issue and reads it after, so systems don't
have to report anything themselves. llm.complete() counts the LLM side; count
each tool call with `meter.tool_calls += 1` where your agent runs a tool.
"""

from dataclasses import dataclass, fields


@dataclass
class Meter:
    llm_calls: int = 0
    cached_calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    tool_calls: int = 0

    def reset(self) -> None:
        for f in fields(self):
            setattr(self, f.name, 0)


meter = Meter()
