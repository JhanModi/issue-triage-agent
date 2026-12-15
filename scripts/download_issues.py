"""Step 0: download closed issues, their comments and the release notes, once, into data/raw/.

Usage:
    python scripts/download_issues.py                      # repo from TRIAGE_REPO in .env
    python scripts/download_issues.py owner/name --max-issues 1500
    python scripts/download_issues.py owner/name --since 2025-06-01
    python scripts/download_issues.py --corpus             # every issue, for search (no comments)

Writes data/raw/<owner>__<name>/:
    issues.json    closed issues, newest first (pull requests skipped)
    comments.json  every comment on those issues
    releases.json  all release notes
    labels.json    the repo's labels
    meta.json      when and how this snapshot was taken
    corpus.json    with --corpus: every issue ever opened, open or closed, oldest first

Why a separate corpus: the issues we grade on are recent and closed, but the
issue they duplicate is often older, or still open. search_issues has to look
through all of them, or duplicate recall is capped before the system even starts.

Everything is saved exactly as GitHub returns it. build_dataset.py decides what to keep.
"""

import argparse
import json
import sys
import time
from collections.abc import Iterator
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import requests

from triage.config import GITHUB_TOKEN, RAW_DIR, TRIAGE_REPO

API = "https://api.github.com"


def make_session(token: str) -> requests.Session:
    session = requests.Session()
    session.headers.update(
        {"Accept": "application/vnd.github+json", "User-Agent": "issue-triage-research"}
    )
    if token:
        session.headers["Authorization"] = f"Bearer {token}"
    return session


def get(session: requests.Session, url: str, params: dict[str, Any] | None = None) -> requests.Response:
    """GET with retries on server errors, and a pause whenever GitHub says to slow down."""
    for attempt in range(6):
        r = session.get(url, params=params, timeout=30)
        if r.status_code in (403, 429):
            if r.headers.get("X-RateLimit-Remaining") == "0":
                reset = int(r.headers.get("X-RateLimit-Reset", time.time() + 60))
                wait = max(reset - int(time.time()), 0) + 5
                print(f"  rate limit reached, waiting {wait}s", flush=True)
                time.sleep(wait)
                continue
            if "Retry-After" in r.headers:
                time.sleep(int(r.headers["Retry-After"]) + 1)
                continue
        if r.status_code >= 500:
            time.sleep(2**attempt)
            continue
        r.raise_for_status()
        return r
    raise RuntimeError(f"Giving up on {url} after repeated errors")


def paginate(session: requests.Session, url: str, params: dict[str, Any]) -> Iterator[dict[str, Any]]:
    """Yield every item from a paginated endpoint, following GitHub's Link headers."""
    next_url: str | None = url
    while next_url:
        r = get(session, next_url, params)
        yield from r.json()
        next_url = r.links.get("next", {}).get("url")
        params = None  # the next URL already carries them


def download_issues(session: requests.Session, repo: str, max_issues: int, since: str | None) -> list[dict]:
    """Closed issues, newest first. The issues endpoint also returns pull requests: skip them."""
    issues: list[dict] = []
    params = {"state": "closed", "sort": "created", "direction": "desc", "per_page": 100}
    for item in paginate(session, f"{API}/repos/{repo}/issues", params):
        if "pull_request" in item:
            continue
        if since and item["created_at"] < since:
            break
        issues.append(item)
        if len(issues) % 100 == 0:
            print(f"  {len(issues)} issues (back to {item['created_at'][:10]})", flush=True)
        if len(issues) >= max_issues:
            break
    return issues


def download_comments(session: requests.Session, repo: str, issues: list[dict]) -> list[dict]:
    """Comments on our issues, from the repo-wide endpoint (100 per request, not one request per issue).

    That endpoint also returns comments on pull requests and on issues we didn't
    keep, so filter by issue number. Stop once comments are older than our oldest issue.
    """
    wanted = {issue["number"] for issue in issues}
    oldest = min(issue["created_at"] for issue in issues)
    comments: list[dict] = []
    seen = 0
    params = {"sort": "created", "direction": "desc", "per_page": 100}
    for comment in paginate(session, f"{API}/repos/{repo}/issues/comments", params):
        if comment["created_at"] < oldest:
            break
        seen += 1
        number = int(comment["issue_url"].rsplit("/", 1)[1])
        if number in wanted:
            comments.append(comment)
        if seen % 1000 == 0:
            print(f"  scanned {seen} comments, kept {len(comments)} (back to {comment['created_at'][:10]})", flush=True)
    return comments


def download_corpus(session: requests.Session, repo: str) -> list[dict]:
    """Every issue in the repo, open or closed, oldest first. Pull requests skipped."""
    corpus: list[dict] = []
    params = {"state": "all", "sort": "created", "direction": "asc", "per_page": 100}
    for item in paginate(session, f"{API}/repos/{repo}/issues", params):
        if "pull_request" in item:
            continue
        corpus.append(item)
        if len(corpus) % 1000 == 0:
            print(f"  {len(corpus)} issues (up to {item['created_at'][:10]})", flush=True)
    return corpus


def save(path: Path, data: Any) -> None:
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description="Download a repo's closed issues, comments and releases.")
    parser.add_argument("repo", nargs="?", default=TRIAGE_REPO, help="owner/name (default: TRIAGE_REPO in .env)")
    parser.add_argument("--max-issues", type=int, default=1500, help="Stop after this many closed issues")
    parser.add_argument("--since", default=None, help="Only issues opened on or after this date (YYYY-MM-DD)")
    parser.add_argument("--corpus", action="store_true", help="Download every issue (open or closed) into corpus.json")
    parser.add_argument("--force", action="store_true", help="Overwrite an existing snapshot")
    args = parser.parse_args()

    if not args.repo or "/" not in args.repo:
        sys.exit("Give the repo as owner/name, or set TRIAGE_REPO in .env")

    out_dir = RAW_DIR / args.repo.replace("/", "__")
    target = out_dir / ("corpus.json" if args.corpus else "meta.json")
    if target.exists() and not args.force:
        sys.exit(f"{target} already exists. The point is to download once; pass --force to replace it.")

    session = make_session(GITHUB_TOKEN)
    limit = get(session, f"{API}/rate_limit").json()["resources"]["core"]
    print(f"GitHub API: {limit['remaining']}/{limit['limit']} requests left this hour")
    if not GITHUB_TOKEN:
        print("No GITHUB_TOKEN in .env: 60 requests an hour, so this will mostly be waiting. Add a token.")

    started = datetime.now(timezone.utc)
    if args.corpus:
        print(f"Downloading every issue from {args.repo} ...")
        corpus = download_corpus(session, args.repo)
        out_dir.mkdir(parents=True, exist_ok=True)
        save(out_dir / "corpus.json", corpus)
        save(out_dir / "corpus_meta.json", {
            "repo": args.repo,
            "downloaded_at": started.isoformat(timespec="seconds"),
            "issues": len(corpus),
            "open": sum(i["state"] == "open" for i in corpus),
        })
        print(f"\nSaved {len(corpus)} issues to {out_dir / 'corpus.json'}")
        return

    print(f"Downloading closed issues from {args.repo} ...")
    issues = download_issues(session, args.repo, args.max_issues, args.since)
    if not issues:
        sys.exit("No closed issues found. Check the repo name and --since.")
    print("Downloading comments ...")
    comments = download_comments(session, args.repo, issues)
    print("Downloading releases and labels ...")
    releases = list(paginate(session, f"{API}/repos/{args.repo}/releases", {"per_page": 100}))
    labels = list(paginate(session, f"{API}/repos/{args.repo}/labels", {"per_page": 100}))

    out_dir.mkdir(parents=True, exist_ok=True)
    save(out_dir / "issues.json", issues)
    save(out_dir / "comments.json", comments)
    save(out_dir / "releases.json", releases)
    save(out_dir / "labels.json", labels)
    meta = {
        "repo": args.repo,
        "downloaded_at": started.isoformat(timespec="seconds"),
        "max_issues": args.max_issues,
        "since": args.since,
        "counts": {
            "issues": len(issues),
            "comments": len(comments),
            "releases": len(releases),
            "labels": len(labels),
        },
        "issues_created": {"oldest": issues[-1]["created_at"], "newest": issues[0]["created_at"]},
    }
    save(out_dir / "meta.json", meta)

    left = get(session, f"{API}/rate_limit").json()["resources"]["core"]["remaining"]
    print(f"\nSaved to {out_dir}")
    print(f"  {len(issues)} issues, opened {issues[-1]['created_at'][:10]} to {issues[0]['created_at'][:10]}")
    print(f"  {len(comments)} comments, {len(releases)} releases, {len(labels)} labels")
    print(f"  took {(datetime.now(timezone.utc) - started).seconds}s, {left} API requests left this hour")


if __name__ == "__main__":
    main()
