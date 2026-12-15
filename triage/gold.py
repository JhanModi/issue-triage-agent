"""The rules that turn what maintainers did into answers (GoldLabels).

Each rule is a guess about maintainer behavior, so each one can be wrong. When a
rule isn't sure, it adds a flag instead of guessing, so you know what to hand-check.

Flags:
  dup_target_not_found   closed as duplicate, but no earlier issue is referenced
  dup_target_newer       closed as duplicate of an issue opened *after* this one;
                         a system searching only the past can't find it
  missing_from_comment   missing-info answer read from a maintainer's reply (noisier
                         than the needs-mre label)
"""

import re
from typing import Any

from triage.schema import LABELS

MAINTAINERS = {"OWNER", "MEMBER", "COLLABORATOR"}

# What a maintainer's first reply asks for -> which checklist field is missing.
ASKS = {
    "version": re.compile(r"\bversion\b|uv --version|uv self version", re.I),
    "error_output": re.compile(
        r"--verbose|\s-v{1,3}\b|\bverbose\b|\blogs?\b|full output|traceback|stack ?trace|error message", re.I
    ),
    "reproduction_steps": re.compile(r"reproduc|\bmre\b|minimal example|steps to", re.I),
    "environment": re.compile(
        r"(which|what) (os|platform)|operating system|\bplatform\b|python version|environment", re.I
    ),
}


def type_label(label_names: list[str]) -> str | None:
    """The issue's type, if it has exactly one of LABELS. Otherwise None."""
    found = [name for name in LABELS if name in label_names]
    return found[0] if len(found) == 1 else None


def issue_refs(text: str, repo: str) -> list[int]:
    """Issue numbers referenced in `text`, as #123 or a full issue URL, in order."""
    pattern = rf"(?:#|github\.com/{re.escape(repo)}/issues/)(\d+)\b"
    return [int(n) for n in re.findall(pattern, text or "")]


def duplicate_target(
    issue: dict[str, Any],
    comments: list[dict[str, Any]],
    opened_at: dict[int, str],
    repo: str,
) -> tuple[int | None, list[str]]:
    """Which earlier issue this one duplicates, read from its comments.

    GitHub doesn't record the target anywhere else. Look in this order:
      1. maintainer comments that mention "dup"
      2. any maintainer comment
      3. anyone's comment
    and take the first referenced number that is a real issue (in `opened_at`, so
    not a pull request) opened before this one.

    opened_at: issue number -> created_at, for every issue in the corpus.
    """
    maintainer = [c for c in comments if c["author_association"] in MAINTAINERS]
    says_dup = [c for c in maintainer if re.search(r"dup", c.get("body") or "", re.I)]
    newer_seen = False
    for pool in (says_dup, maintainer, comments):
        for comment in pool:
            for number in issue_refs(comment.get("body") or "", repo):
                if number == issue["number"] or number not in opened_at:
                    continue
                if opened_at[number] < issue["created_at"]:
                    return number, []
                newer_seen = True
    return None, ["dup_target_newer" if newer_seen else "dup_target_not_found"]


def missing_info(label_names: list[str], comments: list[dict[str, Any]]) -> tuple[list[str], list[str]]:
    """Which checklist fields the reporter left out, and any flags.

    Two sources:
      - the needs-mre label: the reproduction was missing (reliable)
      - the first maintainer reply, if it asks a question: whatever it asks for (noisier)
    """
    missing: set[str] = set()
    flags: list[str] = []
    if "needs-mre" in label_names:
        missing.add("reproduction_steps")
    first = next((c for c in comments if c["author_association"] in MAINTAINERS), None)
    if first and "?" in (first.get("body") or ""):
        asked = {field for field, pattern in ASKS.items() if pattern.search(first["body"])}
        if asked - missing:
            flags.append("missing_from_comment")
        missing |= asked
    return sorted(missing), flags
