"""Compare two saved runs on the same issues, metric by metric, with a paired bootstrap.

Use it when two rows of results.csv have overlapping intervals. It reads the predictions
already saved in results/runs/, so it makes no model calls.

Usage:
    python scripts/compare_runs.py e5b_strict_check e6_missing_info --split dev
"""

import argparse

from triage.config import RUNS_DIR
from triage.data import load_gold, read_jsonl
from triage.evaluate import HEADLINE
from triage.metrics import paired_bootstrap
from triage.schema import RunRecord


def load_run(system: str, split: str) -> dict[int, RunRecord]:
    path = RUNS_DIR / f"{system}_{split}.jsonl"
    if not path.exists():
        raise SystemExit(f"No saved run at {path}. Run: python scripts/run_experiment.py {system} --split {split}")
    return {r.issue_number: r for r in map(RunRecord.model_validate, read_jsonl(path))}


def main() -> None:
    parser = argparse.ArgumentParser(description="Paired comparison of two saved runs.")
    parser.add_argument("system_a", help="The baseline, e.g. e5b_strict_check")
    parser.add_argument("system_b", help="The change, e.g. e6_missing_info")
    parser.add_argument("--split", choices=["dev", "devsub", "test"], default="dev")
    args = parser.parse_args()

    run_a, run_b = load_run(args.system_a, args.split), load_run(args.system_b, args.split)
    gold = [g for g in load_gold(args.split) if g.number in run_a and g.number in run_b]
    print(f"{args.system_b} minus {args.system_a} on {args.split} ({len(gold)} issues in both runs)")
    for name, (metric, gold_of, pred_of) in HEADLINE.items():
        g = [gold_of(x) for x in gold]
        a = [pred_of(run_a[x.number].result) for x in gold]
        b = [pred_of(run_b[x.number].result) for x in gold]
        diff, low, high = paired_bootstrap(metric, g, a, b)
        verdict = "same" if low == high == diff == 0 else "better" if low > 0 else "worse" if high < 0 else "no clear difference"
        print(f"  {name:>14}: {metric(g, a):.3f} -> {metric(g, b):.3f}  diff {diff:+.3f} [{low:+.3f}, {high:+.3f}]  {verdict}")


if __name__ == "__main__":
    main()
