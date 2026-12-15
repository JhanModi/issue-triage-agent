"""The one place every LLM call goes through.

It gives every experiment two things you only want to write once:

  1. A disk cache: re-running a setup you haven't changed is free and instant.
  2. Token counts per call, so evaluate.py can report cost per issue.

The cache is done. The real provider call is yours to write once you've picked
a provider (before Experiment 1). Keep the response close to what the SDK
returns: in Experiment 2 you'll want to see the raw tool-use messages.
"""

import hashlib
import json
from pathlib import Path
from typing import Any

from triage.config import CACHE_DIR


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


def complete(**request: Any) -> dict[str, Any]:
    """Make one LLM call and return the response as a plain dict, checking the cache first.

    Pass the same keyword arguments you'd give the SDK (model, messages, tools, ...).
    Everything in `request` becomes part of the cache key, so changing any of it
    makes a real call.

    TODO (before Experiment 1):
      - On a cache miss, call your provider's SDK with **request and turn the
        response into a dict (both official Python SDKs return Pydantic models,
        so .model_dump() works).
      - Save it with _cache.set(request, response).
      - Return it with "_cached": False, so evaluate.py can tell real spend from replays.
    """
    cached = _cache.get(request)
    if cached is not None:
        return {**cached, "_cached": True}
    raise NotImplementedError("Pick a provider and make the real call here.")
