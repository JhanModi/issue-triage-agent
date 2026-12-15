"""Load and save the dataset files. Plain JSONL: one JSON object per line."""

import json
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from pydantic import BaseModel

from triage.config import GOLD_PATH, ISSUES_PATH
from triage.schema import GoldLabel, Issue


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def write_jsonl(path: Path, rows: Iterable[BaseModel | dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        for row in rows:
            if isinstance(row, BaseModel):
                f.write(row.model_dump_json() + "\n")
            else:
                f.write(json.dumps(row, ensure_ascii=False, default=str) + "\n")


def load_issues() -> dict[int, Issue]:
    """All issues, keyed by number."""
    issues = (Issue.model_validate(row) for row in read_jsonl(ISSUES_PATH))
    return {issue.number: issue for issue in issues}


def load_gold(split: str | None = None) -> list[GoldLabel]:
    """Ground truth for one split ("dev" or "test"), or all of it."""
    gold = [GoldLabel.model_validate(row) for row in read_jsonl(GOLD_PATH)]
    return [g for g in gold if split is None or g.split == split]
