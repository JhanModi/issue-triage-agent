# Issue Triage Agent

Triage new GitHub issues on [astral-sh/uv](https://github.com/astral-sh/uv): label the issue, find the
earlier issue it duplicates, list what information is missing, and draft a reply. Each step is
scored against what the maintainers actually did.

The study asks when an agent is worth it. It starts from a fixed workflow and moves toward a
hand-written agent one change at a time, measuring each step. Everything runs offline on a
snapshot of the repo, with an open model on a laptop GPU, for $0.

## Results

| Run | Change | Label F1 | Dup precision | Dup recall | Missing-info F1 | LLM calls | p50 latency |
|---|---|---|---|---|---|---|---|
| e0-floor | always "bug", the most common dev label; no duplicates, nothing missing | 0.21 | – | 0% | 0.00 | 0 | 0 s |
| e1-workflow | search earlier issues by title (BM25, top 5), then one qwen3.5:4b call picks the label, duplicate and missing info; reply from a template | 0.69 | 17% (4 of 24) | 6% (4 of 70) | 0.16 | 1 | 2.1 s |
| e2-agent | the model writes its own searches and decides when to stop (up to 8 calls), then answers through a checked tool | 0.70 | 4% (15 of 409) | 21% (15 of 70) | 0.12 | 5.1 | 19.5 s |

Scores are on the dev split (1,270 issues opened Jul 2025 to Jun 2026). With that many issues,
the 95% interval on label F1 is about ±0.03. Every metric's interval is in `results/results.csv`.
e2-agent gave no answer on 13% of dev issues (it hit its 8-call limit); those count as wrong.

**Test split** (200 issues opened Jul to mid-Nov 2026, after the model was released): label F1 is
0.26 for e0-floor, 0.65 [0.55, 0.73] for e1-workflow and 0.69 [0.59, 0.76] for e2-agent, and
missing-info F1 is 0.14 for both models. Its 14 duplicates are too few to score. e1-workflow
named 5 and none matched the gold, though two of them look like real duplicates the gold misses
(#21310 → #21309, #23149 → #8947). e2-agent named 49, none matching, and gave up on 10% of issues.

What the metrics mean:
- **Label F1:** macro-F1 over bug, question and enhancement, so the rarer labels count as much
  as "bug". Issues without exactly one of those labels are skipped.
- **Dup precision:** of the duplicates the system named, the share that were the right issue.
- **Dup recall:** of the real duplicates, the share where it named the right issue.
- **Missing-info F1:** micro-F1 over (issue, missing field) pairs, against what a maintainer
  asked for. The fields are version, reproduction steps, error output and environment.

## Problem

uv gets dozens of issues a week. A maintainer's first pass is the same each time: what kind of
issue is this, has it been reported before, and can I act on it or do I need to ask for
something first? Doing that pass automatically sounds easy. The data says otherwise:

- **Duplicates are rare and look like everything else.** 70 of 1,270 dev issues (6%) are
  duplicates with a known original, and almost every issue has similar-looking earlier ones.
  A BM25 score cutoff alone was right less than 4% of the time at every cutoff.
- **Search rarely finds the original.** People describe the same bug in different words. A
  title search ranks the true original first for 16% of dev duplicates, and has it in the top
  20 for only 40%.
- **Maintainers rarely ask for more.** They asked on 182 of 1,270 issues (14%): reproduction
  steps 93, error output 53, environment 43, version 34. A system that asks every time is noise.
- **Bug or question is a judgment call.** "Why does uv do X?" can be either. The labels are
  uneven (bug 499, question 350, enhancement 215), and 206 issues carry no single type label.
- **No looking ahead.** A system sees only what existed when the issue was opened: its title
  and body, plus earlier issues through search. The answers come from what happened later:
  labels, comments, how it was closed.

## Architecture

```
GitHub REST API -> download_issues -> closed issues, comments, releases; all 9,535 issues
                -> build_dataset   -> issues.jsonl   title + body, as opened
                                   -> gold.jsonl     label, duplicate, missing info, from what maintainers did
                                   -> corpus.jsonl   every issue, for search

issue -> system -> label, duplicate_of, missing, reply -> score against gold -> results.csv

e1-workflow:
issue title -> BM25 over issues opened before it -> top 5 candidates
            -> one LLM call with a JSON schema (duplicate_of: one of the 5, or null)
            -> reply from a template

e2-agent:
issue -> model -> search_issues(query) -> results back to the model -> ... (up to 8 calls)
               -> submit_triage(label, duplicate_of, missing)
                  checked: duplicate_of must be an issue it saw, else the error goes back to the model
               -> reply from the same template
```

## What I tried

**Floor (0.21).** Always predict "bug" with no duplicate and nothing missing. Every system has to
beat this, and running it first proved the harness end to end before any model calls.

**Fixed workflow (0.69).** Code decides every step and the model fills in blanks. One call lifts
label F1 from 0.21 to 0.69. On test, the main confusions are bugs called enhancements (16 of 90)
and questions called bugs (12 of 29).

For duplicates I first tried the plan as written: call the top search hit a duplicate when its
BM25 score passes a cutoff tuned on dev. No cutoff worked (precision under 4% at every one), so
the model judges the top 5 candidates instead. The JSON schema allows only those 5 numbers or
null, so it can't invent an issue. It named 24 duplicates on dev and got 4 right. Search is the
bottleneck: the original was among the 5 candidates for only 33% of dev duplicates, so no
model choosing from them can do better than that.

For missing info it over-asks: it flagged 427 dev issues, where maintainers asked on 182.

**Hand-written agent (0.70).** Same model, same search tool, same label and missing-info
instructions. The one change: the model writes its own queries and decides when it has seen
enough. The loop is written by hand, no framework: call the model, run the tools it asks for,
add the results to the conversation, repeat, up to 8 calls. It answers through a
`submit_triage` tool that code checks: a duplicate must be an issue from its own search
results, otherwise the error goes back to the model to fix.

Label F1 is flat (0.69 to 0.70), but that hides two opposite effects. On the 918 labelled dev
issues it answered, it's right 76% of the time against E1's 70% on the same issues. And on 160
issues (13%) it never answered at all.

- **It searches better.** It queries with error messages, commands and setting names instead
  of the title, and rewords when nothing matches. The original turned up in its searches for 33
  of 70 dev duplicates, against 23 in E1's fixed top 5. Duplicate recall went from 6% to 21%.
- **It calls too many things duplicates.** It named 409, a third of all issues, and got 15
  right, so precision fell from 17% to 4%. Seeing more similar issues made it more willing to
  say "duplicate", not better at it. On 18 duplicates it saw the original and didn't pick it.
- **It doesn't know when to stop.** 139 of the 160 give-ups spent all 8 calls searching and
  never answered. Few were stuck in a loop (42 repeated a query word for word). Mostly it kept
  hunting for a better match. On 106 issues it searched for an issue number like "#7575",
  which a keyword search can't look up.
- **It asks for less, but less accurately.** It flagged missing info on 281 issues (E1 427,
  maintainers 182), yet missing-info F1 fell from 0.16 to 0.12.
- **It costs 5 to 10 times as much.** 5.1 model calls and 14,000 input tokens an issue, against
  1 call and 1,300 tokens. Median latency was 19.5 s on dev but 10.3 s on test with the same
  number of calls, so on a laptop wall-clock time is a noisy cost measure; calls and tokens
  are the steady ones.

So the agent loop pays off where the fixed pipeline was capped (it finds more originals and
labels better when it finishes), but it needs limits the workflow never did.

**Next.** E3 works on the tools: a way to open an issue by number (the agent kept trying) and
better search. E4 adds guardrails: force an answer when the call budget runs out, and check a
named duplicate before accepting it.

## Limitations

- **Duplicates are scored against a parsed answer.** GitHub doesn't record which issue a
  duplicate duplicates, so `triage/gold.py` reads it from maintainer comments. 15 duplicates have
  no usable earlier target and are flagged. The gold also misses some duplicates: 2 of E1's 5
  "wrong" ones on test look real.
- **Missing-info answers are noisy.** The `needs-mre` label is reliable. The rest comes from what
  a maintainer's first reply asks for (131 dev issues, flagged `missing_from_comment`).
- **The test set is small and skews easy.** 200 issues and 14 duplicates. Only closed issues are
  included, and recent issues close faster when they're simple.
- **Dev may overlap the model's training data.** Dev issues run from Jul 2025 to Jun 2026; test
  issues were all opened after the model was released.
- **The corpus is today's snapshot.** Search sees today's text of earlier issues, which may have
  been edited since.
- **Long issues are cut.** Bodies past 6,000 characters are truncated. E1 ran with Ollama's
  default 4,096-token window, and one dev issue (#18428, dense logs) was still too long: Ollama
  refused it, and it's counted as wrong. From E2 on, the window is 8,192 tokens (same weights).
- **Replies aren't scored yet.** E1 and E2 fill in a template. Reply grading comes with E4.
- **One repo, one model.** uv and qwen3.5:4b only.

## Running it

Requires Python 3.11+.

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -e ".[openai,dev]"
copy .env.example .env
```

Then set `GITHUB_TOKEN` in `.env`. Any personal access token works, since it only reads public
data, and it raises GitHub's limit from 60 to 5,000 requests an hour.

The model runs on your own GPU, so it's free. Install [Ollama](https://ollama.com/download), then
download the model (3.3 GB, fits a 6 GB GPU), give it an 8k-token window (Ollama's default of 4k
is too small for an agent's growing conversation), and check that it can call tools:

```powershell
ollama pull qwen3.5:4b
ollama create qwen3.5-4b-8k -f ollama/Modelfile
python scripts/check_llm.py
```

Any OpenAI-compatible server works instead: set `LLM_BASE_URL`, `LLM_MODEL` and `LLM_API_KEY` in `.env`.

```powershell
python scripts/download_issues.py            # closed issues, comments, releases, labels
python scripts/download_issues.py --corpus   # every issue, open or closed, for search
python scripts/build_dataset.py              # issues, gold answers, search corpus
python scripts/run_experiment.py e1_workflow --split dev --limit 50   # quick check
python scripts/run_experiment.py e1_workflow --split dev
python scripts/run_experiment.py e2_agent --split dev
pytest
```

Each run adds a row to `results/results.csv` and saves every prediction in `results/runs/`. On a
laptop RTX 3060, E1 takes about 2 seconds an issue (45 minutes for dev) and E2 about 20 seconds
(7 hours for dev). Model responses are cached in `cache/`, so rerunning an unchanged system is
instant, and a stopped run picks up where it left off.

## Project layout

```
triage/
  schema.py          Issue in, TriageResult out; GoldLabel and RunRecord
  config.py          paths and .env settings
  data.py            JSONL loading
  gold.py            rules that turn maintainer actions into answers, with flags for doubtful ones
  retrieval.py       BM25, written out (hybrid and reranking come in E3)
  tools.py           search_issues, date-filtered so a system never sees later issues
  llm.py             every model call: OpenAI-compatible client, disk cache, token counts
  meter.py           counts LLM calls, tokens and tool calls per issue, and traces the agent's steps
  metrics.py         label F1, duplicate precision and recall, missing-info F1, bootstrap intervals
  evaluate.py        run a system, score it, add a row to results.csv
  systems/           one file per experiment: e0_floor, e1_workflow, e2_agent (the loop, by hand)
scripts/             download_issues, build_dataset, run_experiment, check_llm
ollama/Modelfile     qwen3.5:4b with an 8k-token window
data/                gold.jsonl (committed); raw/ and processed/ (gitignored)
results/             results.csv plus one predictions file per run
tests/               schema, gold rules, retrieval, metrics, evaluation, the agent loop; no model calls
```
