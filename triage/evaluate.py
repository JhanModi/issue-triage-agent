"""The harness: run a system over a split, save every prediction, add one row to results.csv.

Get this working with the Experiment 0 floor first. After that, every new
experiment is one new file in triage/systems/ and one new row in the table.
"""

from triage.schema import GoldLabel, RunRecord


def run_system(system_name: str, split: str = "dev", limit: int | None = None) -> list[RunRecord]:
    """Run one system on every issue in a split.

    TODO:
      1. Look the system up in triage.systems.SYSTEMS.
      2. For each issue in the split: time the call and catch exceptions
         (a crash is one failed issue, not a crashed run). Make a RunRecord.
      3. Save all records to results/runs/<system>_<split>.jsonl.
    """
    raise NotImplementedError


def score(records: list[RunRecord], gold: list[GoldLabel]) -> dict[str, float]:
    """Turn RunRecords into one flat dict of metrics.

    TODO: call the functions in triage.metrics, and add cost per issue,
    median latency and (from Experiment 2 on) average tool calls per issue.
    """
    raise NotImplementedError


def append_results_row(system_name: str, split: str, scores: dict[str, float]) -> None:
    """Append one row to results/results.csv.

    TODO: include a timestamp and the model name, so the results table builds
    itself as you climb the ladder.
    """
    raise NotImplementedError
