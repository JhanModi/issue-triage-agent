# Issue Triage Agent

Triage new GitHub issues on [astral-sh/uv](https://github.com/astral-sh/uv): label the issue, find the
earlier issue it duplicates, list what information is missing, and draft a reply. Each part is
scored against what the maintainers actually did.

The study asks when an agent is worth it. It starts from a fixed workflow and moves toward a
hand-written agent one change at a time, measuring each step and letting each result pick the
next experiment. Everything runs offline on a snapshot of the repo, with an open 4B model on a
laptop GPU, for $0.

**Where it ended.** The final system (E6) is a hand-written agent loop over keyword search, with
three guardrails in code: a forced answer when it runs out of calls, a second look at every
duplicate it names, and a rule that only bugs get asked for more information. On 200 held-out
issues opened after the model was released, it labels with macro-F1 0.73 (always "bug": 0.26;
fixed workflow: 0.65), never gives up, and makes about 5 model calls an issue. Duplicates are
still the weak spot: on dev it finds 15 of 70, and 139 of the 154 it names are wrong by the
answer key, though some of those look like real duplicates the key misses. A Streamlit page shows
every step the agent took and lets a person approve or correct its triage before anything is
posted.

## Demo

```powershell
streamlit run demo/app.py
```

A review page for the final system:
- **Pick an issue** from the held-out test set, the dev set, or write your own. Filters jump to
  the cases worth seeing: right duplicates found, duplicates the check dropped, issues where it
  ran out of searches, labels that differ from the maintainers'.
- **See how the agent investigated**, step by step: each search and the issues it returned, each
  triage it submitted and any the checker sent back, the forced answer when it ran out of calls,
  the duplicate check's verdict, and the missing-info rule.
- **Review the triage:** change the label, duplicate, what to ask for or the reply, then approve
  or reject. Decisions are added to `data/reviews.jsonl`. Nothing is posted to GitHub.
- **Compare with the maintainers:** for dev and test issues, a panel shows what they did.

Dev and test issues open on the saved E6 run, so browsing them needs no model. "Run the agent
again" and "Your own" call the model; calls already in the cache replay instantly.

## Results

The main ladder, on the dev split. e6 is the final system; e3, which was dropped, is only in the
subset table further down.

| Run | Change | Label F1 | Dup precision | Dup recall | Missing-info F1 | LLM calls | p50 latency |
|---|---|---|---|---|---|---|---|
| e0-floor | always "bug", the most common dev label; no duplicates, nothing missing | 0.21 | – | 0% | 0.00 | 0 | 0 s |
| e1-workflow | search earlier issues by title (BM25, top 5), then one qwen3.5:4b call picks the label, duplicate and missing info; reply from a template | 0.69 | 17% (4 of 24) | 6% (4 of 70) | 0.16 | 1 | 2.1 s |
| e2-agent | the model writes its own searches and decides when to stop (up to 8 calls), then answers through a checked tool | 0.70 | 4% (15 of 409) | 21% (15 of 70) | 0.12 | 5.1 | 19.5 s |
| e4-force-answer | e2-agent, but if it hasn't answered after 7 calls, the 8th must answer (JSON schema, no searching) | 0.74 | 4% (15 of 395) | 21% (15 of 70) | 0.14 | 5.1 | ≈ 20 s* |
| e5-check-duplicate | e4-force-answer, plus one call that reads both issues and drops a named duplicate unless it's the same problem | 0.74 | 6% (12 of 201) | 17% (12 of 70) | 0.14 | 5.5 | ≈ 21 s* |
| e5b-strict-check | e5's check, but it first writes each issue's problem in one sentence (best of 3 stricter checks on the dev subset) | 0.74 | 10% (15 of 154) | 21% (15 of 70) | 0.14 | 5.5 | ≈ 21 s* |
| **e6-missing-info (final)** | e5b, but missing info is kept only on issues labelled bug (best of 3 fixes on dev; the other two used a model call) | 0.74 | 10% (15 of 154) | 21% (15 of 70) | 0.16 | 5.5 | ≈ 21 s* |

Scores are on the dev split (1,270 issues opened Jul 2025 to Jun 2026). With that many issues,
the 95% interval on label F1 is about ±0.03. Every metric's interval is in `results/results.csv`.
e2-agent gave no answer on 13% of dev issues (it hit its 8-call limit); those count as wrong.
e4-force-answer answers every issue. *e4, e5, e5b and e6 replayed the agent's steps from
e2-agent's cache, so their latency wasn't measured: e4 adds one short call on the 17% of issues
that reach the 8th call, e5 and e5b add another on the 31% where the agent names a duplicate, and
e6 adds none.

**Test split** (200 issues opened Jul to mid-Nov 2026, after the model was released): label F1 is
0.26 for e0-floor, 0.65 [0.55, 0.73] for e1-workflow, 0.69 [0.59, 0.76] for e2-agent and 0.73
[0.64, 0.80] for e4-force-answer. Missing-info F1 is 0.14 for e1 and e2 and 0.10 for e4. Its 14
duplicates are too few to score. e1-workflow named 5 and none matched the gold, though two of
them look like real duplicates the gold misses (#21310 → #21309, #23149 → #8947). e2-agent named
49, none matching, and gave up on 10% of issues; e4-force-answer named 48 and gave up on none.
e5-check-duplicate kept 20 of e4's 48 duplicates and e5b-strict-check 13, still none matching,
with the same labels. Test was run once for e5b, after the dev comparison had picked its check.
e6-missing-info, also run once after its dev comparison, raised missing-info F1 from 0.10 to 0.13
[0.03, 0.24]: it asked on 45 issues instead of 54 (maintainers asked on 13), with the same 4
right asks.

**Dev subset** (300 issues: all 70 dev duplicates plus 230 random others, listed in
`data/dev_subset.json`). A full dev run of an agent takes 7 hours, so from E3 on each change is
compared here first. Duplicates are 23% of the subset instead of 6%, so instead of precision the
table counts false alarms: wrong duplicates named on the 230 issues that aren't duplicates.

| Run | Change | Label F1 | Dups right (of 70) | False alarms (of 230) | Missing-info F1 | Gave up | LLM calls | Input tokens |
|---|---|---|---|---|---|---|---|---|
| e2-agent | as above (scored from its full dev run) | 0.76 | 15 | 77 | 0.09 | 10% | 5.0 | 13,200 |
| e3-tools | adds `get_issue(number)`: open an earlier issue by its number | 0.66 | 17 | 76 | 0.19 | 28% | 5.8 | 16,100 |
| e4-force-answer | back to e2-agent; the 8th call must answer | 0.79 | 15 | 74 | 0.11 | 0% | 5.0 | 13,200 |
| e5-check-duplicate | adds a check on each duplicate e4 names | 0.79 | 12 | 36 | 0.11 | 0% | 5.4 | 13,500 |
| e5b-strict-check | e5 with a stricter check | 0.79 | 15 | 29 | 0.11 | 0% | 5.4 | 13,500 |
| e6-missing-info | e5b; missing info only on bugs | 0.79 | 15 | 29 | 0.14 | 0% | 5.4 | 13,500 |

What the metrics mean:
- **Label F1:** macro-F1 over bug, question and enhancement, so the rarer labels count as much
  as "bug". Issues without exactly one of those labels are skipped.
- **Dup precision:** of the duplicates the system named, the share that were the right issue.
- **Dup recall:** of the real duplicates, the share where it named the right issue.
- **Missing-info F1:** micro-F1 over (issue, missing field) pairs, against what a maintainer
  asked for. The fields are version, reproduction steps, error output and environment.

## Architecture

The final system, E6, in the order it runs:

```
new issue (title + body, as opened)
  -> agent loop: up to 8 calls to qwen3.5:4b, written by hand, no framework
       search_issues(query): BM25 over issues opened before this one -> 5 hits with snippets
       submit_triage(label, duplicate_of, missing)
         checked in code: duplicate_of must be an issue it was shown, else the error goes back
       no answer after 7 calls: the 8th gets no tools and must answer in a JSON schema   (E4)
  -> duplicate check: if it named one, one call reads both issues, writes each problem in
       one sentence, then answers same_problem; false drops the duplicate              (E5, E5b)
  -> missing-info rule: if the label isn't bug, ask for nothing                         (E6)
  -> reply from a template: a duplicate notice, the questions to ask, or a thank-you
  -> human review on the demo page: approve, edit or reject
```

Data and scoring:

```
GitHub REST API -> download_issues -> closed issues, comments, releases; all 9,535 issues
                -> build_dataset   -> issues.jsonl   title + body, as opened
                                   -> gold.jsonl     label, duplicate, missing info, from what maintainers did
                                   -> corpus.jsonl   every issue, for search

issue -> system -> label, duplicate_of, missing, reply -> score against gold -> results.csv
```

Every experiment, as a change to the one before:

```
e1-workflow:
issue title -> BM25 over issues opened before it -> top 5 candidates
            -> one LLM call with a JSON schema (duplicate_of: one of the 5, or null)
            -> reply from a template

e2-agent:
issue -> model -> search_issues(query) -> results back to the model -> ... (up to 8 calls)
               -> submit_triage(label, duplicate_of, missing)
                  checked: duplicate_of must be an issue it saw, else the error goes back to the model
               -> reply from the same template

e3-tools: the same loop, plus get_issue(number) -> date, title, first 1,500 characters of the body

e4-force-answer: e2-agent's loop; if there's no answer after 7 calls, the 8th gets no tools
                 -> must answer in a JSON schema (duplicate_of: an issue it was shown, or null)

e5-check-duplicate: e4-force-answer -> if it names a duplicate, one more call reads both issues
                    -> {"same_problem": true/false}; false drops the duplicate, the rest is kept

e5b-strict-check: e5, but the check answers {"new_issue": one sentence, "earlier_issue": one
                  sentence, "same_problem": true/false}, writing both problems before deciding

e6-missing-info: e5b -> if the label isn't bug, clear the missing info and rewrite the reply
```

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

## What worked and what didn't

| Experiment | Change | Kept? | What happened |
|---|---|---|---|
| E1 fixed workflow | one model call picks from the top 5 search results | baseline | label F1 0.21 → 0.69; duplicates capped by search, which found the original for a third of them |
| E2 agent loop | the model writes its own searches and decides when to stop | yes | duplicate recall 6% → 21% and better labels when it answers, but 13% give-ups and a third of all issues called duplicates |
| E3 `get_issue` tool | open an earlier issue by number | no | fixed the number searches it was built for, but the agent opened issues by habit and give-ups rose from 10% to 28% |
| E4 forced answer | the 8th call must answer | yes | give-ups 13% → 0, label F1 0.70 → 0.74 |
| E5 duplicate check | a second call reads both issues | yes | wrong duplicate replies 380 → 189 |
| E5b strict check | the check writes both problems down first | yes | 189 → 139 with no right duplicate lost |
| E6 missing-info rule | only bugs get asked for more | yes | missing-info F1 0.142 → 0.160, a small gain whose paired interval excludes zero |

Tried and dropped along the way: a BM25 score cutoff for duplicates (right under 4% of the time
at every cutoff), the duplicate check with the model's thinking on (7 times slower and worse), a
stricter "unsure means no" check (lost 6 of 15 right duplicates), and two model-based
missing-info fixes (both scored lower than the one-line rule).

## Experiment log

Each experiment in full, in the order it ran. The number in brackets is dev label F1, unless
noted.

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

**A tool to open an issue by number (0.66 on the subset).** E2 searched for an issue number
like "#7575" on 106 dev issues: half the time a number the new issue mentions, half the time one
from its own results whose 300-character snippet wasn't enough. Keyword search can't look up a
number, so E3 adds `get_issue(number)`, built for exactly those two needs: it returns the date,
title and first 1,500 characters of an earlier issue (later issues stay hidden). Nothing else
changed, and E2's own requests were checked to be byte-identical after the loop was shared.

It fixed that failure and caused a bigger one:
- **Number searches are gone.** 23 subset issues had one in E2, 3 in E3.
- **It opens issues by habit, not need.** It opened at least one issue on 293 of 300, about 2 per
  issue. After its first search it opened a result 243 times, and searched again only 56.
- **Give-ups nearly tripled, from 10% to 28%.** Opening issues spends the same 8-call budget, and
  it still rarely decides it has seen enough. That explains most of the drop in label F1: on the
  168 labelled issues both answered, accuracy is about the same (E2 0.82, E3 0.79).
- **Duplicates didn't improve.** 17 right against 15 is 6 gained and 4 lost, which is noise, and
  false alarms didn't move (76 against 77). It saw the original slightly less often (29 against
  33), because it searched less.
- **It costs more:** 16% more model calls and 22% more input tokens.
- Missing-info F1 rose from 0.09 to 0.19, but the interval is wide (0.08 to 0.31) and nothing in
  the change targets it.

The lesson: a tool that's offered gets used, and it changes how the agent spends its whole
budget, not just the step it was built for. E2 is still the best system.

**A forced final answer (0.74).** Back to E2, with one change: if the agent hasn't answered
after 7 calls, the 8th can't search. It's told "You are out of searches. Give your final triage
now." and must reply in a JSON schema that only allows a valid triage, the mechanism E1 used.
The budget stays at 8 calls and steps 1 to 7 are exactly E2's, so they replayed from E2's cache:
the full dev run took 22 minutes instead of 7 hours.

- **No more give-ups:** 0 on dev and test, down from 13% and 10%.
- **Label F1 rose from 0.70 to 0.74 on dev, and from 0.69 to 0.73 on test.** The intervals
  overlap, but this isn't noise: the two runs give identical answers on 1,068 of 1,270 dev
  issues, and the gain comes from the forced answers, 148 of 198 labelled ones right where E2
  had nothing.
- **Duplicates are unchanged.** Forced answers almost never name one (2 of 219), so recall stays
  at 15 of 70, and wrong duplicates named on the 8th call are gone (409 named, now 395).
- **A new failure: forced answers hedge.** 186 of the 219 ask for missing info, where maintainers
  asked on 43, nearly always for reproduction steps. Missing-info F1 still rose (0.12 to 0.14),
  since a give-up scored nothing, but flagged issues went from 281 to 444, against 182.
- **Reserving the 8th call costs something too.** E2 answered 59 issues on its 8th call; E4
  changed 42 of those answers, dropping some wrong duplicates and adding reproduction-step
  requests. No right duplicate was lost.

The lesson: stopping is a guardrail the loop should own, not something left to the model. How
it stops matters too: a forced answer with no way to say "not sure" pushes the doubt somewhere
else, here into asking for reproduction steps. E4 is now the best system.

**A second look at each duplicate (0.74).** E4 told 380 dev authors their issue was a duplicate
when it wasn't, the most damaging mistake a triage bot can make. The agent picks from
300-character snippets, and "looks similar" is enough for it. E5 adds one model call after the
agent answers: it reads the new issue and the named earlier one (its first 1,500 characters) and
answers in JSON whether they're the same problem. If not, the duplicate is dropped and the label
and missing info are kept. Only the checks were new calls, so the full dev run took minutes.

- **Wrong duplicate replies halved, from 380 to 189.** On issues that aren't duplicates, it
  dropped 185 of the agent's 354 claims.
- **It cost 3 of the 15 right ones.** Recall fell from 21% to 17%; precision rose from 4% to 6%.
- **It's still too lenient.** It agreed with the agent on 169 of those 354 (48%). Asked "same
  problem?" about two issues that look alike, the small model says yes about half the time.
- **Some "wrong" answers may be right.** On real duplicates where the agent named a different
  original than the answer key, the check kept 20 of 26. In 3 of them the named issue is itself
  a duplicate of the same original: a chain the answer key can't credit.
- **It's cheap:** 0.3 extra calls and 300 extra input tokens an issue (2%). Labels and missing
  info are identical to E4's.
- On test it dropped 28 of the 48 named duplicates; none of E4's were right to begin with.

The lesson: a separate check that sees more than the agent did catches about half of its
mistakes for very little cost. But a checker made from the same small model shares its bias
toward "yes". E5 is now the best system: 3 right duplicates traded for 191 fewer wrong ones.

**A stricter check (E5b, 0.74).** E5's check still agreed with the agent on 48% of the issues
that aren't duplicates. E5b keeps everything else about E5 and tries three stricter checks, each
changing one thing about E5's. They were compared on the dev subset with a rule set before
running them: keep at least E5's 12 of 15 right duplicates, then fewest wrong duplicate replies.
Test wasn't run until the winner was picked.

| Check (on the 115 duplicates e4 named in the dev subset) | Right kept (of 15) | Wrong replies | Time per check |
|---|---|---|---|
| E5's | 12 | 56 | 2 s |
| **reason_first:** write each issue's problem in one sentence, then decide | **15** | **45** | 3 s |
| thinking: E5's check with the model's thinking on | 14 | 59 | 21 s; 5 gave no verdict |
| unsure_is_no: "true" only if confident one fix would close both | 9 | 25 | 1 s |

reason_first won. On full dev:
- **Wrong duplicate replies fell from 189 to 139** (E4: 380). On issues that aren't duplicates it
  agreed with the agent 35% of the time, down from 48%.
- **No right duplicate was lost.** Recall is back to 21%, and precision rose from 6% to 10%.
- **Thinking didn't help.** It was 7 times slower, sometimes thought past its 2,048-token limit
  without answering, and kept more wrong duplicates than E5. Making the model commit to what each
  issue is about before deciding worked better than letting it think freely.
- **unsure_is_no shows the trade-off:** the strictest rule removed the most wrong duplicates but
  also 6 of the 15 right ones.
- On test it named 13 duplicates (E5: 20), none matching the gold. Labels and missing info are
  identical to E4's.

**The answer key may be part of the problem.** In reason_first's sentences, several "wrong"
duplicates it keeps look real: #14835 and #13638 report the same `cargo install` error word for
word, #15078 and #15057 the same `uv sync` failure, #15401 and #10942 the same jemalloc crash on
a Raspberry Pi 5. The gold only knows the duplicates maintainers marked, so 139 is an upper
bound on wrong replies until a sample is checked by hand.

**Over-asking (E6, missing info 0.16).** E5b asks the author for more information on 444 dev
issues, where maintainers asked on 182, and only 49 of its 465 asks match:
- **Forced answers ask on 186 of the 219 issues that reach them**, nearly always for reproduction
  steps. The agent's own answers ask less often but are no more accurate (9% right).
- **On issues it labels question or enhancement, 3 of its 112 asks are right.**
- **Two thirds of the asks are for reproduction steps** (43 of 335 right). Asks for the version
  (2 of 74) and environment (0 of 17) are no better than guessing.

E6 keeps the agent's steps exactly as E5b's and changes only the missing-info decision after it.
Three fixes were compared on full dev (the subset has only 36 issues where maintainers asked),
with a rule set before running them: highest missing-info F1; ties go to fewer model calls.

| Fix | Missing-info F1 | Asks on (of 1,270) | Asks right | Extra model calls |
|---|---|---|---|---|
| none (E5b) | 0.142 [0.107, 0.180] | 444 | 49 of 465 | 0 |
| **bugs_only:** a rule in code; only an issue labelled bug can be missing info | **0.160** [0.118, 0.199] | **341** | **46 of 353** | **0** |
| check_asks: a call quotes what the issue says about each thing asked for and keeps only what's needed | 0.121 [0.078, 0.164] | 176 | 25 of 190 | 444 |
| separate: a call notes what the issue gives, then decides what to ask, ignoring the agent's list | 0.067 [0.043, 0.094] | 173 | 25 of 520 | 1,270 |

bugs_only won:
- **It removed 109 wrong asks and 3 right ones.** Missing-info F1 rose from 0.14 to 0.16 on dev,
  0.11 to 0.14 on the subset and 0.10 to 0.13 on test, with every other answer unchanged.
- **The gain is small but real.** Each system's own interval overlaps the other's, so I added a
  paired comparison (`scripts/compare_runs.py`): it resamples the same issues for both systems, so
  the luck they share cancels out. The gain's interval excludes zero on all three splits: +0.017
  [+0.004, +0.028] on dev, +0.025 [+0.009, +0.046] on the subset, +0.023 [+0.003, +0.051] on test.
- **The rule isn't true of the gold.** Maintainers asked on 60 questions and 12 feature requests.
  It helps only because the agent's asks on those were nearly all wrong.
- **check_asks couldn't tell right asks from wrong ones.** It dropped 49% of the right asks and 60%
  of the wrong ones, close to a coin flip, and cost a call on a third of the issues.
- **separate over-asked in a new way.** On 101 issues it asked for all four fields: anything the
  issue didn't state, it treated as missing.

The lesson: a free rule in code beat both model calls. Neither check could judge what a maintainer
needs, and the target is noisy too: 131 of the 182 dev answers come from reading a maintainer's
first reply. E6 still asks on 341 issues, nearly twice as many as maintainers.

## What the label mistakes show

E6 gets 262 of 1,064 labelled dev issues wrong. The biggest confusion is questions called bugs
(148), then bugs called questions (34) and questions called feature requests (30).

**Most labels are the author's own choice.** Each of uv's three issue forms sets a label
automatically: the bug report form sets bug, the feature request form enhancement, the question
form question. The form shows in the issue text as its headings, so the agent can see it.

| Labelled dev issues | Issues | E6 right |
|---|---|---|
| Maintainers kept the form's label | 824 | 707 |
| Maintainers changed it | 161 | 29 |
| Filed without a form | 79 | 66 |

- **The agent overrides the author's form 148 times and is right on 29.** The other 119 are
  almost half of its label mistakes.
- **Copying the form's label would score label F1 0.83, against E6's 0.74** (paired gain +0.09,
  interval +0.07 to +0.12). But it would catch none of the 161 issues maintainers relabelled,
  and catching those is the real triage work. A label score that high would mostly measure
  agreement with the author, so label results are best read as two numbers: how many of the
  author's right labels a system keeps, and how many wrong ones it catches. The experiments stop
  at E6, so this rule wasn't built.
- **Questions called bugs have two causes.** 114 are bug reports that maintainers changed to
  question. In the 12 I read, the maintainer's reply was mostly "this is expected", "see the
  docs" or "the problem is in your code". Telling those apart needs uv's documented behaviour,
  which the agent has no tool for. Another 30 were filed with the question form but quote an
  error message, and the model reads the error as a bug.
- **It isn't the agent loop.** Forced answers account for only 35 of the 148, and E1, with no
  loop, made the same mistake on 84 of the same issues.

## Key learnings

1. **An agent loop pays off only with limits in code.** Letting the model write its own searches
   found nearly four times as many right duplicates and labelled better, but left alone it often didn't stop
   (13% gave up) and called a third of all issues duplicates. Every fix that stuck was a few lines
   of code around the model: a checked submit tool, a forced final answer, a rule for missing info.
2. **A tool changes more than the step it was built for.** `get_issue` fixed exactly the failure
   it targeted and nearly tripled give-ups, because the agent opened issues by habit and spent
   its budget doing it.
3. **A second look helps, but a checker made from the same small model shares its bias.** The
   duplicate check halved wrong duplicate replies. Making it write down what each issue is about
   before deciding beat turning on the model's thinking, which was slower and kept more mistakes.
4. **A cheap rule can beat a model call.** For missing info, a one-line rule beat two model-based
   checks, which couldn't tell a needed request from an unneeded one.
5. **Check the answer key before trusting a score.** The gold misses some duplicates, part of its
   missing-info answers are read from comments, and most labels come from the author's choice of
   form. Several "errors" were the key's, and one trivial rule would have raised label F1 by 0.09
   without doing any triage.
6. **Small differences need rules set in advance and paired comparisons.** Each variant sweep had
   its selection rule written down before running, tuning stayed on dev, and test was run once
   per experiment. When intervals overlapped, a paired bootstrap on the same issues settled it.
7. **Caching every model call made the ladder affordable.** An experiment that changes only later
   steps replays the agent's earlier calls from disk, so a full dev run took minutes instead of
   7 hours.

## Limitations

- **Duplicates remain unsolved.** On dev the final system finds 15 of 70 and is wrong on 139 of
  the 154 it names; on test it named 13 and none matched the answer key. Search is the ceiling:
  the agent's searches turned up the original for about half of the dev duplicates.
- **Duplicates are scored against a parsed answer.** GitHub doesn't record which issue a
  duplicate duplicates, so `triage/gold.py` reads it from maintainer comments. 15 duplicates have
  no usable earlier target and are flagged. The gold also misses some duplicates: several "wrong"
  ones on dev and test look real (e.g. #14835 and #13638 report the same error word for word).
- **Labels mostly reflect the author's choice of form.** See the label findings above: 84% of
  issues filed with a form keep the label the form set.
- **Missing-info answers are noisy.** The `needs-mre` label is reliable. The rest comes from what
  a maintainer's first reply asks for (131 dev issues, flagged `missing_from_comment`). The final
  system still asks on 341 dev issues, where maintainers asked on 182.
- **Replies aren't scored.** They're a template filled from the other three answers; the demo
  leaves the final wording to the reviewer.
- **The test set is small and skews easy.** 200 issues and 14 duplicates. Only closed issues are
  included, and recent issues close faster when they're simple.
- **Dev may overlap the model's training data.** Dev issues run from Jul 2025 to Jun 2026; test
  issues were all opened after the model was released.
- **Latency after E3 wasn't measured.** E4 to E6 replayed the agent's calls from the cache, so
  their recorded times are near zero. Calls and tokens are the reliable cost measures.
- **The corpus is today's snapshot.** Search sees today's text of earlier issues, which may have
  been edited since.
- **Long issues are cut.** Bodies past 6,000 characters are truncated. E1 ran with Ollama's
  default 4,096-token window, and one dev issue (#18428, dense logs) was still too long: Ollama
  refused it, and it's counted as wrong. From E2 on, the window is 8,192 tokens (same weights).
- **One repo, one model.** uv and qwen3.5:4b only.

## Running it

Requires Python 3.11+.

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -e ".[openai,demo,dev]"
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
python scripts/run_experiment.py e3_tools --split devsub   # the 300-issue subset, about 2 hours
python scripts/run_experiment.py e4_force_answer --split dev   # minutes if e2_agent's dev run is cached
python scripts/run_experiment.py e5_check_duplicate --split dev
python scripts/run_experiment.py e5b_strict_check --split dev
python scripts/run_experiment.py e6_missing_info --split dev
python scripts/compare_runs.py e5b_strict_check e6_missing_info --split dev   # paired, no model calls
pytest
streamlit run demo/app.py                    # the review page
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
  retrieval.py       BM25, written out
  tools.py           search_issues and get_issue, date-filtered so a system never sees later issues
  llm.py             every model call: OpenAI-compatible client, disk cache, token counts
  meter.py           counts LLM calls, tokens and tool calls per issue, and traces the agent's steps
  metrics.py         label F1, duplicate precision and recall, missing-info F1, bootstrap intervals,
                     paired bootstrap for comparing two systems
  evaluate.py        run a system, score it, add a row to results.csv
  systems/           one file per experiment: e0_floor, e1_workflow, e2_agent (the loop, by hand), e3_tools,
                     e4_force_answer, e5_check_duplicate, e5b_strict_check, e6_missing_info
scripts/             download_issues, build_dataset, run_experiment, compare_runs, check_llm
demo/app.py          the Streamlit review page; its theme is in .streamlit/config.toml
ollama/Modelfile     qwen3.5:4b with an 8k-token window
data/                gold.jsonl and dev_subset.json (committed); raw/ and processed/ (gitignored)
results/             results.csv plus one predictions file per run
tests/               schema, gold rules, retrieval, metrics, evaluation, the agent loop; no model calls
```
