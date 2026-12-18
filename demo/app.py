"""Review page for the final system (E6): see how the agent looked into an issue, then approve
or correct its triage before anything reaches the author.

Run from the repo root:
    streamlit run demo/app.py

Dev and test issues open on the saved E6 run, so they need no model. "Run the agent again" and
"Your own issue" call the model through triage.llm, whose cache replays known calls instantly.
"""

import html
import json
import re
import time
from datetime import datetime, timezone
from typing import Any, get_args

import streamlit as st
from openai import APIConnectionError

from triage.config import DATA_DIR, LLM_BASE_URL, RUNS_DIR
from triage.data import load_gold, load_issues, read_jsonl
from triage.meter import meter
from triage.schema import LABELS, GoldLabel, Issue, MissingField, RunRecord, TriageResult
from triage.systems import SYSTEMS
from triage.systems.e1_workflow import reply
from triage.tools import get_issue

SYSTEM = "e6_missing_info"
REVIEWS = DATA_DIR / "reviews.jsonl"
GITHUB = "https://github.com/astral-sh/uv/issues/"
SOURCES = {"Test": "test", "Dev": "dev", "Your own": None}
FIELD_NAMES = {
    "version": "uv version",
    "reproduction_steps": "Steps to reproduce",
    "error_output": "Full error output",
    "environment": "OS and Python version",
}
FIELDS = list(get_args(MissingField))
FORMS = {"bug": "bug report form", "question": "question form", "enhancement": "feature request form"}
STEP_COLORS = {
    "search": "#2F5BEA",
    "submit": "#1A2233",
    "forced": "#C98A0B",
    "error": "#D1453B",
    "check": "#7A5AF8",
    "rule": "#5A6478",
}

CSS = """
<style>
.block-container {max-width: 1240px; padding-top: 3rem;}
[data-testid="stMarkdownContainer"] p.app-title {font-size: 15px; font-weight: 600; color: #1A2233; margin: 0;}
[data-testid="stMarkdownContainer"] p.app-sub {font-size: 14px; color: #5A6478; margin: 2px 0 26px; max-width: 75ch;}
.issue-num {font-family: "Geist Mono", ui-monospace, monospace; font-size: 15px; color: #5A6478;}
.issue-title {font-size: 28px; line-height: 1.22; font-weight: 600; letter-spacing: -0.015em;
  color: #1A2233; margin: 4px 0 10px; max-width: 40ch;}
[data-testid="stMarkdownContainer"] p.section-title {font-size: 17px; font-weight: 600; color: #1A2233; margin: 0 0 2px;}
[data-testid="stMarkdownContainer"] p.section-sub {font-size: 14px; color: #5A6478; margin: 0 0 14px;}
[data-testid="stNumberInputStepDown"], [data-testid="stNumberInputStepUp"] {display: none;}
.issue-meta {display: flex; flex-wrap: wrap; gap: 6px 18px; font-size: 14px; color: #5A6478; margin-bottom: 14px;}
[data-testid="stMarkdownContainer"] ol.rail {list-style: none; margin: 4px 0 0; padding: 0;}
[data-testid="stMarkdownContainer"] li.step {position: relative; margin: 0; padding: 0 0 22px 44px;}
[data-testid="stMarkdownContainer"] li.step::before {content: ""; position: absolute; left: 14px; top: 32px; bottom: 4px; width: 2px; background: #E2E7EE;}
[data-testid="stMarkdownContainer"] li.step:last-child::before {display: none;}
.node {position: absolute; left: 0; top: 0; width: 30px; height: 30px; border-radius: 50%;
  display: grid; place-items: center; background: #FFFFFF; border: 2px solid var(--c); color: var(--c);
  font: 600 12px "Geist Mono", ui-monospace, monospace;}
[data-testid="stMarkdownContainer"] p.step-title {font-size: 15px; font-weight: 600; color: #1A2233; line-height: 30px; margin: 0;}
.step-body {font-size: 14px; color: #3A4458; line-height: 1.5;}
.q {font-family: "Geist Mono", ui-monospace, monospace; font-size: 13px; background: #EEF2FB; color: #22325F;
  padding: 3px 8px; border-radius: 6px; display: inline-block; margin: 2px 0 6px;}
.hits a {display: block; color: #1A2233; text-decoration: none; padding: 2px 0; overflow: hidden;
  text-overflow: ellipsis; white-space: nowrap; max-width: 62ch;}
.hits a:hover {color: #2F5BEA;}
.hits .n {font-family: "Geist Mono", ui-monospace, monospace; font-size: 13px; color: #5A6478; margin-right: 6px;}
.hits a.picked {font-weight: 600;}
.quiet {color: #5A6478;}
.err {color: #B3261E; margin-top: 4px;}
.tag {display: inline-block; border-radius: 999px; padding: 1px 10px; margin: 2px 4px 2px 0; font-size: 13px;
  font-weight: 500; color: var(--c); background: color-mix(in srgb, var(--c) 11%, white);}
.mono {font-family: "Geist Mono", ui-monospace, monospace; font-size: 13px;}
.verdict {display: grid; grid-template-columns: max-content 1fr; gap: 6px 16px; font-size: 14px; margin: 4px 0 8px;}
.verdict dt {color: #5A6478;}
.verdict dd {margin: 0;}
</style>
"""

esc = html.escape


def form_of(body: str) -> str | None:
    """Which uv issue form the author filled in, read from its headings. Each form sets a label."""
    heads = {h.strip().lower() for h in re.findall(r"^#{2,3} *(.+)$", body, re.M)}
    if "question" in heads:
        return "question"
    if {"summary", "platform", "version"} <= heads:
        return "bug"
    if {"summary", "example"} <= heads:
        return "enhancement"
    return None


def tag(text: str, color: str) -> str:
    return f'<span class="tag" style="--c:{color}">{esc(text)}</span>'


def label_tag(label: str | None) -> str:
    colors = {"bug": "#D1453B", "question": "#7A5AF8", "enhancement": "#1F9D6B"}
    return tag(label or "no label", colors.get(label or "", "#5A6478"))


def answer_tags(answer: dict[str, Any]) -> str:
    dup = answer.get("duplicate_of")
    parts = [label_tag(answer.get("label")), tag(f"duplicate of #{dup}" if dup else "not a duplicate", "#2F5BEA")]
    parts += [tag(f"ask for {FIELD_NAMES.get(m, m).lower()}", "#C98A0B") for m in answer.get("missing") or []]
    return "".join(parts)


# --- data -------------------------------------------------------------------


@st.cache_resource(show_spinner="Loading issues and the search index…")
def all_issues() -> dict[int, Issue]:
    issues = load_issues()
    get_issue(1, datetime.now(timezone.utc))  # builds the search index once, for hit titles
    return issues


@st.cache_resource
def split_data(split: str) -> tuple[dict[int, GoldLabel], dict[int, RunRecord]]:
    gold = {g.number: g for g in load_gold(split)}
    runs = {r.issue_number: r for r in map(RunRecord.model_validate, read_jsonl(RUNS_DIR / f"{SYSTEM}_{split}.jsonl"))}
    return gold, runs


def steps(record: RunRecord, tool: str) -> list[dict[str, Any]]:
    return [s for s in record.trace if s.get("tool") == tool]


FILTERS = {
    "Every issue": lambda r, g: True,
    "It found the right duplicate": lambda r, g: bool(g.duplicate_of) and r.result.duplicate_of == g.duplicate_of,
    "It named a duplicate": lambda r, g: r.result.duplicate_of is not None,
    "The check dropped a duplicate": lambda r, g: any(not s["same"] for s in steps(r, "check_duplicate")),
    "It ran out of searches": lambda r, g: bool(steps(r, "final_answer")),
    "It asks the author for more": lambda r, g: bool(r.result.missing),
    "Its label differs from the maintainers'": lambda r, g: bool(g.label) and r.result.label != g.label,
}


def run_live(issue: Issue) -> tuple[RunRecord, int]:
    """Run the frozen system on one issue and record it the way the harness does."""
    meter.reset()
    start = time.perf_counter()
    result = SYSTEMS[SYSTEM](issue)
    record = RunRecord(
        system=SYSTEM,
        issue_number=issue.number,
        result=result,
        latency_s=round(time.perf_counter() - start, 2),
        llm_calls=meter.llm_calls,
        input_tokens=meter.input_tokens,
        output_tokens=meter.output_tokens,
        tool_calls=meter.tool_calls,
        trace=list(meter.trace),
    )
    return record, meter.cached_calls


def run_with_status(issue: Issue) -> tuple[RunRecord, int] | None:
    with st.status("The agent is looking into the issue…", expanded=False) as status:
        try:
            out = run_live(issue)
        except APIConnectionError:
            status.update(label="Couldn't reach the model", state="error")
            st.error(f"No model server answered at {LLM_BASE_URL or 'the default address'}. Start Ollama, then try again.")
            return None
        status.update(label="The agent finished", state="complete")
    return out


def reviews() -> list[dict[str, Any]]:
    return read_jsonl(REVIEWS) if REVIEWS.exists() else []


# --- rendering --------------------------------------------------------------


def describe(step: dict[str, Any], issue: Issue, number: int, queries: dict[str, int], final: TriageResult) -> tuple[str, str, str]:
    """One trace step as (kind, title, body html)."""
    tool = step.get("tool")
    if tool == "search_issues":
        query = step["query"]
        repeat = queries.setdefault(query, number)
        note = f' <span class="quiet">Same search as step {repeat}.</span>' if repeat != number else ""
        links = []
        for n in step["hits"]:
            doc = get_issue(n, issue.created_at)
            picked = ' class="picked"' if n == final.duplicate_of else ""
            title = esc(doc["title"]) if doc else ""
            links.append(f'<a{picked} href="{GITHUB}{n}" target="_blank"><span class="n">#{n}</span>{title}</a>')
        hits = "".join(links) or '<span class="quiet">No earlier issue matched.</span>'
        return "search", "Searched earlier issues", f'<span class="q">{esc(query)}</span>{note}<div class="hits">{hits}</div>'
    if tool in ("submit_triage", "final_answer"):
        body = answer_tags(step.get("args") or {})
        if step.get("error"):
            return "error", "Submitted a triage, and the checker sent it back", body + f'<div class="err">{esc(step["error"])}</div>'
        if tool == "final_answer":
            return "forced", "Ran out of searches, so it had to answer", body
        return "submit", "Submitted its triage", body
    if tool == "check_duplicate":
        n = step["number"]
        link = f'<a href="{GITHUB}{n}" target="_blank" class="mono">#{n}</a>'
        if step["same"]:
            return "check", "Read both issues side by side: same problem", f"Kept {link} as the duplicate."
        return "check", "Read both issues side by side: different problem", f"Dropped {link} and rewrote the reply."
    if tool == "missing_info":
        before, after = step["before"], step["after"]
        asked = ", ".join(FIELD_NAMES[m].lower() for m in before)
        if not before:
            return "rule", "Nothing to ask the author", ""
        if after == before:
            return "rule", "Kept its request for more information", f"It will ask for {asked}."
        return "rule", "Dropped its request for more information", f"Only bugs get asked for more, so it won't ask for {asked}."
    if tool is None:
        return "error", "Wrote plain text instead of using a tool, and was reminded to", f'<span class="quiet">{esc(step.get("text", ""))}</span>'
    return "error", f"Called {esc(str(tool))}", esc(step.get("error", ""))


def render_trace(record: RunRecord, issue: Issue) -> None:
    queries: dict[str, int] = {}
    items = []
    for i, step in enumerate(record.trace, 1):
        kind, title, body = describe(step, issue, i, queries, record.result)
        items.append(
            f'<li class="step"><span class="node" style="--c:{STEP_COLORS[kind]}">{i}</span>'
            f'<p class="step-title">{title}</p><div class="step-body">{body}</div></li>'
        )
    st.markdown(f'<ol class="rail">{"".join(items)}</ol>', unsafe_allow_html=True)


def render_issue_head(issue: Issue) -> None:
    form = form_of(issue.body)
    meta = [f"Opened {issue.created_at.day} {issue.created_at:%b %Y}"]
    meta.append(f"Filed with the {FORMS[form]}" if form else "Filed without a form")
    if issue.number:
        meta.append(f'<a href="{GITHUB}{issue.number}" target="_blank">Open on GitHub</a>')
    number = f"#{issue.number}" if issue.number else "New issue"
    st.markdown(
        f'<div class="issue-num">{number}</div><div class="issue-title" role="heading" aria-level="1">{esc(issue.title)}</div>'
        f'<div class="issue-meta">{"".join(f"<span>{m}</span>" for m in meta)}</div>',
        unsafe_allow_html=True,
    )
    with st.expander("Issue text"):
        with st.container(height=320, border=False):
            st.markdown(issue.body or "_No description._")


def review_panel(key: str, source: str, issue: Issue, record: RunRecord) -> None:
    agent = record.result
    defaults = {"label": agent.label, "dup": agent.duplicate_of, "missing": list(agent.missing), "reply": agent.reply, "note": ""}
    for name, value in defaults.items():
        st.session_state.setdefault(f"{key}:{name}", value)

    with st.container(border=True):
        st.markdown(
            '<p class="section-title">Suggested triage</p><p class="section-sub">Change anything that\'s wrong, '
            "then approve or reject. Nothing is posted from here.</p>",
            unsafe_allow_html=True,
        )
        label = st.segmented_control("Label", LABELS, key=f"{key}:label") or agent.label
        form = form_of(issue.body)
        if form and agent.label != form:
            st.caption(
                f"The author used the {FORMS[form]}, which labels it {form}. On dev, the agent overrode "
                "the author's form 148 times and was right 29 of them."
            )
        dup = st.number_input("Duplicate of", min_value=1, step=1, placeholder="Not a duplicate", key=f"{key}:dup")
        missing = st.pills(
            "Ask the author for", FIELDS, selection_mode="multi", format_func=FIELD_NAMES.get, key=f"{key}:missing"
        )
        if st.button("Rewrite the reply from these fields", type="tertiary", icon=":material/edit_note:", key=f"{key}:rewrite"):
            edited = TriageResult(label=label, duplicate_of=dup, missing=[m for m in FIELDS if m in missing])
            st.session_state[f"{key}:reply"] = reply(edited)
        text = st.text_area("Reply to the author", height=110, key=f"{key}:reply")
        note = st.text_input("Note for the log (optional)", key=f"{key}:note")

        approve, reject = st.columns(2)
        decision = None
        if approve.button("Approve", type="primary", width="stretch", key=f"{key}:approve"):
            decision = "approved"
        if reject.button("Reject", width="stretch", key=f"{key}:reject"):
            decision = "rejected"
        if decision:
            final = {"label": label, "duplicate_of": dup, "missing": [m for m in FIELDS if m in missing], "reply": text}
            suggested = {**agent.model_dump(), "missing": [m for m in FIELDS if m in agent.missing]}
            changed = [f for f in final if final[f] != suggested[f]]
            row = {
                "reviewed_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "issue": issue.number,
                "source": source,
                "system": SYSTEM,
                "decision": decision,
                "changed": changed,
                "agent": agent.model_dump(),
                "final": final,
                "note": note,
            }
            REVIEWS.parent.mkdir(parents=True, exist_ok=True)
            with open(REVIEWS, "a", encoding="utf-8") as f:
                f.write(json.dumps(row) + "\n")
            st.toast(f"{decision.capitalize()} {'#' + str(issue.number) if issue.number else 'your issue'}. Saved to data/reviews.jsonl.")

        past = [r for r in reviews() if r["source"] == source and r["issue"] == issue.number]
        if past:
            last = past[-1]
            edits = f", changing {', '.join(last['changed'])}" if last["changed"] else " as suggested"
            st.caption(f"Last review: {last['decision']} on {last['reviewed_at'][:10]}{edits}.")


def maintainers_panel(gold: GoldLabel, agent: TriageResult) -> None:
    with st.expander("What the maintainers did"):
        dup = f'<a class="mono" href="{GITHUB}{gold.duplicate_of}" target="_blank">#{gold.duplicate_of}</a>' if gold.duplicate_of else "Not a duplicate"
        asked = "".join(tag(FIELD_NAMES[m], "#C98A0B") for m in gold.missing) or "Nothing"
        st.markdown(
            f'<dl class="verdict"><dt>Label</dt><dd>{label_tag(gold.label) if gold.label else "No single type label"}</dd>'
            f"<dt>Duplicate of</dt><dd>{dup}</dd><dt>Asked the author for</dt><dd>{asked}</dd></dl>",
            unsafe_allow_html=True,
        )
        same = [name for name, ok in [("label", gold.label == agent.label), ("duplicate", gold.duplicate_of == agent.duplicate_of),
                                      ("missing info", sorted(gold.missing) == sorted(agent.missing))] if ok]
        st.caption(f"The agent matched them on: {', '.join(same)}." if same else "The agent matched them on nothing here.")


def show(key: str, source: str, issue: Issue, record: RunRecord, cached: int | None, gold: GoldLabel | None) -> None:
    render_issue_head(issue)
    if record.result is None:
        st.error(f"The agent failed on this issue: {record.error}")
        return
    left, right = st.columns([7, 5], gap="large")
    with left:
        how = (
            f"Ran just now: {record.llm_calls} model calls, {cached} replayed from the cache, {record.latency_s:.1f} s."
            if cached is not None
            else f"From the saved E6 run: {record.llm_calls} model calls."
        )
        st.markdown(
            f'<p class="section-title">How the agent investigated</p><p class="section-sub">{how} '
            f"{record.tool_calls} tool calls, {record.input_tokens:,} tokens in, {record.output_tokens:,} out.</p>",
            unsafe_allow_html=True,
        )
        render_trace(record, issue)
        if issue.number and st.button("Run the agent again", icon=":material/replay:", key=f"{key}:run"):
            out = run_with_status(issue)
            if out:
                st.session_state.setdefault("live", {})[key] = out
                for name in ("label", "dup", "missing", "reply", "note"):
                    st.session_state.pop(f"{key}:{name}", None)
                st.rerun()
    with right:
        review_panel(key, source, issue, record)
        if gold:
            maintainers_panel(gold, record.result)


# --- page -------------------------------------------------------------------

st.set_page_config(page_title="uv issue triage", page_icon=":material/inbox:", layout="wide")
st.markdown(CSS, unsafe_allow_html=True)
st.markdown(
    '<p class="app-title">uv issue triage</p>'
    '<p class="app-sub">A local 4B model searches earlier issues, then suggests a label, a duplicate, what to '
    "ask the author and a reply. A maintainer checks every suggestion here before anything is posted.</p>",
    unsafe_allow_html=True,
)

issues = all_issues()
with st.sidebar:
    st.markdown("### Issues")
    source_name = st.segmented_control("Source", list(SOURCES), default="Dev", label_visibility="collapsed") or "Dev"
    split = SOURCES[source_name]
    if split:
        gold, runs = split_data(split)
        st.caption(
            "Held out: 200 issues opened after the model was released."
            if split == "test"
            else "The 1,270 issues the system was built and tuned on."
        )
        default_filter = 1 if split == "dev" else 0
        which = st.selectbox("Show issues where", list(FILTERS), index=default_filter)
        numbers = [n for n in sorted(runs, reverse=True) if runs[n].result and FILTERS[which](runs[n], gold[n])]
        st.caption(f"{len(numbers)} of {len(runs)} issues.")
        number = st.selectbox(
            "Issue", numbers, format_func=lambda n: f"#{n}  {issues[n].title}", placeholder="No issue matches"
        )
    else:
        st.caption("Paste any uv issue. The agent searches every issue opened before now. This needs Ollama running.")
        with st.form("own"):
            title = st.text_input("Title")
            body = st.text_area("Description", height=220)
            submitted = st.form_submit_button("Triage this issue", type="primary", width="stretch")
    st.divider()
    review_count = st.empty()  # filled at the end, so it counts a review saved on this run

if split:
    if number is None:
        st.info("No issue matches this filter. Pick another one in the sidebar.")
    else:
        key = f"{split}:{number}"
        record, cached = st.session_state.get("live", {}).get(key, (runs[number], None))
        show(key, split, issues[number], record, cached, gold[number])
else:
    if submitted:
        if not title.strip():
            st.warning("Give the issue a title first.")
        else:
            issue = Issue(number=0, title=title.strip(), body=body.strip(), created_at=datetime.now(timezone.utc))
            out = run_with_status(issue)
            if out:
                st.session_state["own_run"] = (issue, *out)
                for name in ("label", "dup", "missing", "reply", "note"):
                    st.session_state.pop(f"own:{name}", None)
    if "own_run" in st.session_state:
        issue, record, cached = st.session_state["own_run"]
        show("own", "own", issue, record, cached, None)
    else:
        st.info("Write an issue in the sidebar and the agent will triage it here.")

saved = len(reviews())
review_count.caption(f"{saved} review{'s' if saved != 1 else ''} saved in data/reviews.jsonl." if saved else "No reviews saved yet.")
