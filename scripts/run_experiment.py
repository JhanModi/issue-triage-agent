"""Run one system on a split and add its row to results/results.csv.

Usage:
    python scripts/run_experiment.py e1_workflow --split dev --limit 50
"""

import argparse

from triage.data import load_gold
from triage.evaluate import append_results_row, run_system, score


def main() -> None:
    parser = argparse.ArgumentParser(description="Run one triage system and score it.")
    parser.add_argument("system", help="A name from triage.systems.SYSTEMS, e.g. e1_workflow")
    parser.add_argument("--split", choices=["dev", "devsub", "test"], default="dev")
    parser.add_argument("--limit", type=int, default=None, help="Only the first N issues, for quick dev runs")
    args = parser.parse_args()

    records = run_system(args.system, split=args.split, limit=args.limit)
    scores = score(records, load_gold(args.split))
    append_results_row(args.system, args.split, scores)

    print(f"\n{args.system} on {args.split} ({len(records)} issues)")
    for name, value in scores.items():
        if name.endswith(("_lo", "_hi")):
            continue
        ci = f"  [{scores[name + '_lo']:.3f}, {scores[name + '_hi']:.3f}]" if f"{name}_lo" in scores else ""
        shown = str(value) if isinstance(value, int) else f"{value:.3f}"
        print(f"  {name:>18}: {shown}{ci}")
    print("\nnan = undefined (e.g. precision when the system never names a duplicate)")


if __name__ == "__main__":
    main()
