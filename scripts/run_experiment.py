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
    parser.add_argument("--split", choices=["dev", "test"], default="dev")
    parser.add_argument("--limit", type=int, default=None, help="Only the first N issues, for quick dev runs")
    args = parser.parse_args()

    records = run_system(args.system, split=args.split, limit=args.limit)
    scores = score(records, load_gold(args.split))
    append_results_row(args.system, args.split, scores)

    for name, value in scores.items():
        print(f"{name:>28}: {value:.3f}")


if __name__ == "__main__":
    main()
