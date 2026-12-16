"""Check the LLM setup: is the server up, does the model answer, can it call a tool?

Usage:
    python scripts/check_llm.py

Makes one tool-calling request through triage.llm.complete(), then the same
request again to show the cache answering instantly.
"""

import json
import sys
import time

from triage.config import LLM_BASE_URL, LLM_MODEL
from triage.llm import complete
from triage.meter import meter

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "search_issues",
            "description": "Search past uv GitHub issues by keywords, to check for duplicates.",
            "parameters": {
                "type": "object",
                "properties": {"query": {"type": "string", "description": "Search keywords"}},
                "required": ["query"],
            },
        },
    }
]

REQUEST = {
    "messages": [
        {"role": "system", "content": "You triage GitHub issues for uv. Check for duplicates with search_issues first."},
        {"role": "user", "content": "`uv sync` fails with 'No solution found' after I added torch to my project."},
    ],
    "tools": TOOLS,
    "reasoning_effort": "none",
}


def main() -> None:
    if not LLM_MODEL:
        sys.exit("LLM_MODEL isn't set in .env")
    print(f"Model {LLM_MODEL} at {LLM_BASE_URL or 'the default OpenAI URL'}")

    calls = []
    for attempt in ("first call", "same call again"):
        meter.reset()
        start = time.perf_counter()
        try:
            response = complete(**REQUEST)
        except Exception as e:
            sys.exit(f"Call failed: {type(e).__name__}: {e}\nIs Ollama running? Check with `ollama list`.")
        message = response["choices"][0]["message"]
        calls = [(c["function"]["name"], json.loads(c["function"]["arguments"])) for c in message.get("tool_calls") or []]
        print(
            f"  {attempt:>15}: {time.perf_counter() - start:5.2f}s  cached={response['_cached']}  "
            f"tokens in/out {meter.input_tokens}/{meter.output_tokens}  tool calls: {calls or 'none'}"
        )
    print("OK: the model can call tools." if calls else "The model answered but didn't call the tool.")


if __name__ == "__main__":
    main()
