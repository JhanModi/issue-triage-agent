"""Step 2: turn data/raw/ into the files every experiment reads.

Usage:
    python scripts/build_dataset.py
    python scripts/build_dataset.py --test-start 2026-07-01 --test-end 2026-11-15

Writes:
  data/processed/issues.jsonl    the issues we grade on: only what existed when each was opened
  data/processed/corpus.jsonl    every issue in the repo (title + body), for search_issues
  data/processed/releases.jsonl  release notes with their publish dates, for search_releases
  data/gold.jsonl                what the maintainers did: the answers (see triage/gold.py)

The split, by the date each issue was opened:
  dev   dev-start  .. test-start   iterate on this as much as you like
  test  test-start .. test-end     touch it once per experiment, at the end
  (left out) after test-end        too recent: only the quick-to-close issues are closed
                                   yet, so they'd make an unusually easy test set

Put test-start after your model's knowledge cutoff, so it can't have memorized the
answers. July 2026 is after the cutoff of the model this skeleton was built with;
check yours once you pick a provider.

Hand-checked corrections go in data/gold_fixes.jsonl, one JSON object per line,
e.g. {"number": 21954, "duplicate_of": 18317}. They're applied on top every time,
so re-running this script never erases your work.
"""

import argparse
import json
import sys
from collections import Counter, defaultdict
from typing import Any

from triage.config import CORPUS_PATH, GOLD_FIXES_PATH, GOLD_PATH, ISSUES_PATH, RAW_DIR, RELEASES_PATH, TRIAGE_REPO
from triage.data import read_jsonl, write_jsonl
from triage.gold import duplicate_target, missing_info, type_label
from triage.schema import GoldLabel, Issue, Release


def load(path) -> Any:
    if not path.exists():
        sys.exit(f"Missing {path}. Run scripts/download_issues.py first (and --corpus).")
    return json.loads(path.read_text(encoding="utf-8"))


def to_issue(raw: dict[str, Any]) -> Issue:
    return Issue(
        number=raw["number"],
        title=(raw.get("title") or "").strip(),
        body=raw.get("body") or "",
        created_at=raw["created_at"],
    )


def split_for(created_at: str, args: argparse.Namespace) -> str | None:
    day = created_at[:10]
    if args.dev_start <= day < args.test_start:
        return "dev"
    if args.test_start <= day < args.test_end:
        return "test"
    return None


def apply_fixes(gold: list[GoldLabel]) -> int:
    if not GOLD_FIXES_PATH.exists():
        return 0
    by_number = {g.number: i for i, g in enumerate(gold)}
    applied = 0
    for fix in read_jsonl(GOLD_FIXES_PATH):
        i = by_number.get(fix["number"])
        if i is None:
            print(f"  fix for #{fix['number']} skipped: not in dev or test")
            continue
        gold[i] = GoldLabel.model_validate({**gold[i].model_dump(), **fix, "hand_checked": True})
        applied += 1
    return applied


def main() -> None:
    parser = argparse.ArgumentParser(description="Build issues, corpus, releases and gold from data/raw/.")
    parser.add_argument("repo", nargs="?", default=TRIAGE_REPO, help="owner/name (default: TRIAGE_REPO in .env)")
    parser.add_argument("--dev-start", default="2025-07-01")
    parser.add_argument("--test-start", default="2026-07-01")
    parser.add_argument("--test-end", default="2026-11-15")
    args = parser.parse_args()

    raw_dir = RAW_DIR / args.repo.replace("/", "__")
    raw_issues = load(raw_dir / "issues.json")
    raw_comments = load(raw_dir / "comments.json")
    raw_corpus = load(raw_dir / "corpus.json")
    raw_releases = load(raw_dir / "releases.json")

    comments_by_issue: dict[int, list[dict]] = defaultdict(list)
    for c in sorted(raw_comments, key=lambda c: c["created_at"]):
        comments_by_issue[int(c["issue_url"].rsplit("/", 1)[1])].append(c)
    opened_at = {i["number"]: i["created_at"] for i in raw_corpus}

    issues: list[Issue] = []
    gold: list[GoldLabel] = []
    for raw in sorted(raw_issues, key=lambda i: i["created_at"]):
        split = split_for(raw["created_at"], args)
        if split is None:
            continue
        labels = [label["name"] for label in raw["labels"]]
        comments = comments_by_issue[raw["number"]]
        flags: list[str] = []

        duplicate_of = None
        if raw.get("state_reason") == "duplicate":
            duplicate_of, dup_flags = duplicate_target(raw, comments, opened_at, args.repo)
            flags += dup_flags
        missing, missing_flags = missing_info(labels, comments)
        flags += missing_flags

        issues.append(to_issue(raw))
        gold.append(
            GoldLabel(
                number=raw["number"],
                label=type_label(labels),
                duplicate_of=duplicate_of,
                missing=missing,
                split=split,
                flags=flags,
            )
        )

    fixes = apply_fixes(gold)
    corpus = [to_issue(raw) for raw in sorted(raw_corpus, key=lambda i: i["created_at"])]
    releases = [
        Release(tag=r["tag_name"], name=r.get("name") or "", body=r.get("body") or "", published_at=r["published_at"])
        for r in sorted(raw_releases, key=lambda r: r.get("published_at") or "")
        if r.get("published_at") and not r.get("draft")
    ]

    write_jsonl(ISSUES_PATH, issues)
    write_jsonl(GOLD_PATH, gold)
    write_jsonl(CORPUS_PATH, corpus)
    write_jsonl(RELEASES_PATH, releases)

    print(f"Wrote {len(issues)} issues, {len(gold)} answers, {len(corpus)} corpus issues, {len(releases)} releases")
    if fixes:
        print(f"Applied {fixes} hand-checked fixes from {GOLD_FIXES_PATH.name}")
    for split in ("dev", "test"):
        rows = [g for g in gold if g.split == split]
        print(f"\n{split}: {len(rows)} issues")
        print(f"  labels:      {dict(Counter(g.label or '(none)' for g in rows).most_common())}")
        print(f"  duplicates:  {sum(g.duplicate_of is not None for g in rows)} with a target")
        print(f"  missing:     {sum(bool(g.missing) for g in rows)} issues, "
              f"{dict(Counter(f for g in rows for f in g.missing).most_common())}")
        print(f"  flags:       {dict(Counter(f for g in rows for f in g.flags).most_common())}")


if __name__ == "__main__":
    main()
