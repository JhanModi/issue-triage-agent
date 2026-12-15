from triage.gold import duplicate_target, issue_refs, missing_info, type_label

REPO = "astral-sh/uv"


def comment(body, who="NONE"):
    return {"body": body, "author_association": who}


def test_type_label_needs_exactly_one_type():
    assert type_label(["bug", "area:windows"]) == "bug"
    assert type_label(["bug", "question"]) is None
    assert type_label(["documentation"]) is None
    assert type_label([]) is None


def test_issue_refs_finds_hashes_and_urls():
    text = "Same as #123, also https://github.com/astral-sh/uv/issues/456 but not #12a"
    assert issue_refs(text, REPO) == [123, 456]


def test_duplicate_prefers_maintainer_dup_comment():
    issue = {"number": 500, "created_at": "2026-01-10T00:00:00Z"}
    opened = {100: "2025-01-01T00:00:00Z", 200: "2025-06-01T00:00:00Z"}
    comments = [
        comment("I think it's like #100"),  # a reporter's guess, earlier
        comment("Duplicate of #200", who="MEMBER"),
    ]
    assert duplicate_target(issue, comments, opened, REPO) == (200, [])


def test_duplicate_skips_pull_requests_and_itself():
    issue = {"number": 500, "created_at": "2026-01-10T00:00:00Z"}
    opened = {100: "2025-01-01T00:00:00Z"}  # 300 isn't in the corpus: a pull request
    comments = [comment("Fixed by #300, see #500, dupe of #100", who="MEMBER")]
    assert duplicate_target(issue, comments, opened, REPO) == (100, [])


def test_duplicate_of_newer_issue_is_flagged_not_used():
    issue = {"number": 500, "created_at": "2026-01-10T00:00:00Z"}
    opened = {600: "2026-02-01T00:00:00Z"}
    comments = [comment("Duplicate of #600", who="MEMBER")]
    assert duplicate_target(issue, comments, opened, REPO) == (None, ["dup_target_newer"])


def test_duplicate_with_no_reference_is_flagged():
    issue = {"number": 500, "created_at": "2026-01-10T00:00:00Z"}
    assert duplicate_target(issue, [comment("Closing", who="MEMBER")], {}, REPO) == (None, ["dup_target_not_found"])


def test_missing_info_from_label_is_not_flagged():
    assert missing_info(["needs-mre"], []) == (["reproduction_steps"], [])


def test_missing_info_from_first_maintainer_question():
    comments = [
        comment("Same problem here"),
        comment("Can you share the output with --verbose? Which uv version?", who="MEMBER"),
        comment("What platform are you on?", who="MEMBER"),  # not the first maintainer reply
    ]
    assert missing_info([], comments) == (["error_output", "version"], ["missing_from_comment"])


def test_maintainer_statement_without_question_adds_nothing():
    assert missing_info([], [comment("This is fixed in the latest version.", who="MEMBER")]) == ([], [])
