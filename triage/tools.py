"""The tools systems use to look things up.

- Experiment 1 calls these directly, in a fixed order.
- Experiment 2 hands them to the model, which decides when to call them.
- Experiment 3 is mostly about improving this file.

The `before` argument is your leakage guard: when triaging an issue opened at
time T, a tool must only return things that existed before T.
"""

from datetime import datetime
from functools import cache
from typing import Any

from triage.config import CORPUS_PATH
from triage.data import read_jsonl
from triage.retrieval import SearchIndex

SNIPPET_CHARS = 300


@cache
def _issue_index() -> SearchIndex:
    """Every issue in the repo (data/processed/corpus.jsonl), built once per run."""
    docs = [
        {**row, "text": f"{row['title']}\n{row['body'] or ''}"} for row in read_jsonl(CORPUS_PATH)
    ]
    return SearchIndex(docs)


def search_issues(query: str, before: datetime, k: int = 5) -> list[dict[str, Any]]:
    """Past issues similar to `query`, opened before `before`.

    Each result: number, title, snippet, created_at, score. No state or labels:
    the corpus is a snapshot from today, so those would leak what happened later.
    """
    hits = _issue_index().search(query, k=k, before=before)
    return [
        {
            "number": doc["number"],
            "title": doc["title"],
            "snippet": (doc["body"] or "")[:SNIPPET_CHARS],
            "created_at": doc["created_at"],
            "score": round(score, 2),
        }
        for doc, score in hits
    ]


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


# What the model sees in Experiment 2, next to the function it describes so the two
# can't drift apart. `before` and `k` are not offered: the agent loop fills them in,
# so the model can't search the future.
SEARCH_ISSUES_TOOL = {
    "type": "function",
    "function": {
        "name": "search_issues",
        "description": (
            "Keyword search (BM25) over uv's earlier issues, opened before the one you are triaging. "
            "Returns up to 5: number, date, title and the start of the body. Distinctive words work "
            "best: an error message, a command, a setting or a feature name."
        ),
        "parameters": {
            "type": "object",
            "properties": {"query": {"type": "string", "description": "Words to search for"}},
            "required": ["query"],
        },
    },
}
