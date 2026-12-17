"""The harness: run a system over a split, save every prediction, add one row to results.csv.

Every experiment is scored here the same way, so rows in results.csv are always
comparable. A new experiment is a new file in triage/systems/, nothing more.
"""

import csv
import statistics
import time
from datetime import datetime

from triage.config import LLM_MODEL, RESULTS_CSV, RUNS_DIR
from triage.data import load_gold, load_issues, write_jsonl
from triage.meter import meter
from triage.metrics import (
    bootstrap_ci,
    duplicate_precision,
    duplicate_recall,
    label_macro_f1,
    missing_info_f1,
)
from triage.schema import GoldLabel, RunRecord
from triage.systems import SYSTEMS

# Headline metrics: each gets a 95% confidence interval (name_lo, name_hi).
HEADLINE = {
    "label_f1": (label_macro_f1, lambda g: g.label, lambda r: r.label if r else None),
    "dup_precision": (duplicate_precision, lambda g: g.duplicate_of, lambda r: r.duplicate_of if r else None),
    "dup_recall": (duplicate_recall, lambda g: g.duplicate_of, lambda r: r.duplicate_of if r else None),
    "missing_f1": (missing_info_f1, lambda g: g.missing, lambda r: list(r.missing) if r else []),
}


def run_system(system_name: str, split: str = "dev", limit: int | None = None) -> list[RunRecord]:
    """Run one system on every issue in a split and save the records to results/runs/."""
    if system_name not in SYSTEMS:
        raise SystemExit(f"Unknown system {system_name!r}. Choose from: {', '.join(SYSTEMS)}")
    triage = SYSTEMS[system_name]
    issues = load_issues()
    gold = load_gold(split)[:limit]

    records: list[RunRecord] = []
    for n, g in enumerate(gold, 1):
        meter.reset()
        start = time.perf_counter()
        result, error = None, None
        try:
            result = triage(issues[g.number])
        except NotImplementedError:
            raise SystemExit(f"{system_name} isn't written yet: it raised NotImplementedError.")
        except Exception as e:  # one crash is one failed issue, not a crashed run
            error = f"{type(e).__name__}: {e}"
        records.append(
            RunRecord(
                system=system_name,
                issue_number=g.number,
                result=result,
                error=error,
                latency_s=round(time.perf_counter() - start, 4),
                llm_calls=meter.llm_calls,
                input_tokens=meter.input_tokens,
                output_tokens=meter.output_tokens,
                tool_calls=meter.tool_calls,
                trace=meter.trace,
            )
        )
        if n % 100 == 0:
            print(f"  {n}/{len(gold)} issues", flush=True)

    write_jsonl(RUNS_DIR / f"{system_name}_{split}.jsonl", records)
    return records


def score(records: list[RunRecord], gold: list[GoldLabel]) -> dict[str, float]:
    """Turn RunRecords into one flat dict: headline metrics with CIs, then running costs."""
    by_number = {g.number: g for g in gold}
    golds = [by_number[r.issue_number] for r in records]
    results = [r.result for r in records]

    scores: dict[str, float] = {}
    for name, (metric, gold_of, pred_of) in HEADLINE.items():
        g = [gold_of(x) for x in golds]
        p = [pred_of(x) for x in results]
        scores[name] = metric(g, p)
        scores[f"{name}_lo"], scores[f"{name}_hi"] = bootstrap_ci(metric, g, p)

    n = len(records)
    scores["issues"] = n
    scores["error_rate"] = sum(r.error is not None for r in records) / n
    scores["median_latency_s"] = statistics.median(r.latency_s for r in records)
    scores["avg_llm_calls"] = sum(r.llm_calls for r in records) / n
    scores["avg_tool_calls"] = sum(r.tool_calls for r in records) / n
    scores["avg_input_tokens"] = sum(r.input_tokens for r in records) / n
    scores["avg_output_tokens"] = sum(r.output_tokens for r in records) / n
    return scores


def append_results_row(system_name: str, split: str, scores: dict[str, float]) -> None:
    """Append one row to results/results.csv. Later experiments may add columns; old rows keep blanks."""
    row = {
        "timestamp": datetime.now().isoformat(timespec="seconds"),
        "system": system_name,
        "split": split,
        "model": LLM_MODEL or "-",
        **{k: round(v, 4) if isinstance(v, float) else v for k, v in scores.items()},
    }
    rows = []
    if RESULTS_CSV.exists():
        with open(RESULTS_CSV, newline="", encoding="utf-8") as f:
            rows = list(csv.DictReader(f))
    rows.append(row)
    columns = list(dict.fromkeys(k for r in rows for k in r))
    RESULTS_CSV.parent.mkdir(parents=True, exist_ok=True)
    with open(RESULTS_CSV, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=columns, restval="")
        writer.writeheader()
        writer.writerows(rows)
