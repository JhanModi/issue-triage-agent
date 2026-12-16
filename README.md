# When is an agent worth it?

An offline study of GitHub issue triage: from a fixed workflow to an agent written by hand,
changing one thing at a time and measuring each step against what the maintainers actually did.

For each issue, the system predicts:

- **Type label:** what kind of issue it is
- **Duplicate:** one earlier issue number, or none
- **Missing info:** from a fixed checklist (version, steps to reproduce, error output, ...)
- **Draft reply,** backed by evidence

Repo studied: [astral-sh/uv](https://github.com/astral-sh/uv) · Dev: 1,270 issues (Jul 2025 – Jun 2026) · Test: 200 issues (Jul – mid-Nov 2026) · Search corpus: 9,535 issues · Model: qwen3.5:4b, running locally with Ollama on a 6 GB laptop GPU ($0 per run)

## Results

Test split (200 issues). Brackets: 95% bootstrap confidence interval. Full rows, dev included, in `results/results.csv`.

| # | System | Label F1 | Dup P / R | Missing-info F1 | Cost / issue | Latency |
|---|---|---|---|---|---|---|
| E0 | Most-common-label floor | 0.261 [0.241, 0.279] | – / 0.00 | 0.00 | $0 | ~0 s |
| E1 | Fixed workflow | | | | | |
| E2 | Hand-written agent | | | | | |
| E3 | Tool engineering | | | | | |
| E4 | Guardrails + verification | | | | | |

Optional, if results make them worth it: E5 routing, E6 planning + state, E7 multi-agent (LangGraph).

## Layout

```
triage/
  schema.py      the contract: Issue in, TriageResult out
  config.py      paths and .env settings
  data.py        JSONL loading
  gold.py        rules that turn maintainer actions into answers (with flags)
  llm.py         every LLM call: disk cache + token counts
  retrieval.py   search indexes (BM25 -> hybrid -> rerank)
  tools.py       search_issues / search_releases / search_docs, date-filtered
  metrics.py     F1s, duplicate P/R, citation checks, bootstrap CIs
  evaluate.py    run a system, score it, add a row to results.csv
  systems/       one file per experiment: e0_floor, e1_workflow, e2_agent, ...
scripts/         download_issues, build_dataset, run_experiment
data/            raw/ and processed/ (gitignored), gold.jsonl (committed)
results/         results.csv + per-run predictions
notes.md         Step 0: what maintainers actually do
```

## Setup

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -e ".[openai,dev]"
copy .env.example .env
pytest
```

The LLM runs locally and costs nothing. Install [Ollama](https://ollama.com), pull the model, and check that it can call tools:

```powershell
ollama pull qwen3.5:4b
python scripts/check_llm.py
```

Any OpenAI-compatible server works instead: change `LLM_BASE_URL`, `LLM_MODEL` and `LLM_API_KEY` in `.env`.

## Running an experiment

```powershell
python scripts/run_experiment.py e1_workflow --split dev --limit 50
```

## Limitations

- **Duplicate targets are parsed from comments.** GitHub doesn't record which issue a duplicate duplicates, so `triage/gold.py` reads it from maintainer comments; 9 duplicates have no usable earlier target and are flagged.
- **Missing-info answers are partly noisy.** `needs-mre` is reliable; the rest comes from what a maintainer's first reply asks for (flagged `missing_from_comment`).
- **The test set is small and skews easy.** 200 issues, 14 duplicates. Only issues already closed are included, and recent issues close faster when they're simple.
- **The corpus is today's snapshot.** Titles and bodies may have been edited after they were opened.

_Add more as you go: the single docs snapshot, ..._
