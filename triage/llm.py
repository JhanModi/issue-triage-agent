"""The one place every LLM call goes through.

It gives every experiment two things you only want to write once:

  1. A disk cache: re-running a setup you haven't changed is free and instant.
  2. Token counts per call, so evaluate.py can report cost per issue.

Calls go to any OpenAI-compatible server, set in .env (LLM_BASE_URL, LLM_MODEL).
This project uses Ollama on the laptop GPU with qwen3.5:4b: free and unlimited.
Responses stay close to what the server returns, chat.completions format, so in
Experiment 2 you see the raw tool-call messages yourself.

qwen3.5 thinks (writes hidden reasoning) before answering by default. Pass
reasoning_effort="none" to turn that off: about 5x fewer tokens and much faster.
Whether thinking helps a 4B model is an experiment worth running, so it isn't
decided here.
"""

import hashlib
import json
from pathlib import Path
from typing import Any

from openai import OpenAI

from triage.config import CACHE_DIR, LLM_API_KEY, LLM_BASE_URL, LLM_MODEL
from triage.meter import meter


class DiskCache:
    """Stores each response at cache/<sha256 of the request>.json."""

    def __init__(self, directory: Path = CACHE_DIR):
        self.directory = Path(directory)

    @staticmethod
    def key(request: dict[str, Any]) -> str:
        canonical = json.dumps(request, sort_keys=True, ensure_ascii=False, default=str)
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()

    def get(self, request: dict[str, Any]) -> dict[str, Any] | None:
        path = self.directory / f"{self.key(request)}.json"
        if not path.exists():
            return None
        return json.loads(path.read_text(encoding="utf-8"))

    def set(self, request: dict[str, Any], response: dict[str, Any]) -> None:
        self.directory.mkdir(parents=True, exist_ok=True)
        path = self.directory / f"{self.key(request)}.json"
        path.write_text(json.dumps(response, ensure_ascii=False), encoding="utf-8")


_cache = DiskCache()


def _record_usage(response: dict[str, Any], cached: bool) -> None:
    """Add one call's tokens to the meter. Cached replays count too: cost per issue
    should say what the system would cost live, not what this rerun happened to cost."""
    usage = response.get("usage") or {}
    meter.llm_calls += 1
    meter.cached_calls += int(cached)
    # Anthropic names them input/output_tokens, OpenAI prompt/completion_tokens.
    meter.input_tokens += usage.get("input_tokens", usage.get("prompt_tokens", 0)) or 0
    meter.output_tokens += usage.get("output_tokens", usage.get("completion_tokens", 0)) or 0


_client: OpenAI | None = None


def client() -> OpenAI:
    """The OpenAI-compatible client, created on first use."""
    global _client
    if _client is None:
        # Local servers ignore the key, but the client requires a non-empty one.
        _client = OpenAI(base_url=LLM_BASE_URL or None, api_key=LLM_API_KEY or "unused")
    return _client


def complete(**request: Any) -> dict[str, Any]:
    """Make one chat.completions call and return the response as a plain dict, checking the cache first.

    Pass the same keyword arguments as client().chat.completions.create(): messages,
    tools, reasoning_effort, ... `model` defaults to LLM_MODEL from .env.
    Everything in `request` becomes part of the cache key, so changing any of it
    makes a real call.

    The answer is in response["choices"][0]["message"]: "content" for text,
    "tool_calls" when the model wants to use a tool.
    """
    request = {"model": LLM_MODEL, **request}
    cached = _cache.get(request)
    if cached is not None:
        _record_usage(cached, cached=True)
        return {**cached, "_cached": True}

    response = client().chat.completions.create(**request).model_dump()
    _cache.set(request, response)
    _record_usage(response, cached=False)
    return {**response, "_cached": False}
