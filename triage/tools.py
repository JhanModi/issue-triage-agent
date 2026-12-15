"""The tools systems use to look things up.

- Experiment 1 calls these directly, in a fixed order.
- Experiment 2 hands them to the model, which decides when to call them.
- Experiment 3 is mostly about improving this file.

The `before` argument is your leakage guard: when triaging an issue opened at
time T, a tool must only return things that existed before T.
"""

from datetime import datetime
from typing import Any


def search_issues(query: str, before: datetime, k: int = 5) -> list[dict[str, Any]]:
    """Past issues similar to `query`, opened before `before`.

    Each result: number, title, snippet, state, created_at, score.
    TODO: back this with triage.retrieval.SearchIndex over data/processed/issues.jsonl.
    """
    raise NotImplementedError


def search_releases(query: str, before: datetime, k: int = 3) -> list[dict[str, Any]]:
    """Release notes published before `before` that match `query`.

    Useful for spotting "this was already fixed in vX.Y".
    """
    raise NotImplementedError


def search_docs(query: str, k: int = 3) -> list[dict[str, Any]]:
    """Docs passages matching `query`, from one snapshot taken at the start of the test window.

    Docs pages have no reliable dates, so this tool can't filter by `before`.
    Note that as a limitation in the README.
    """
    raise NotImplementedError


# Experiment 2: the tool definitions you send to the model (name, description,
# input schema) go here too, next to the functions they describe, so the
# description and the code can't drift apart.
