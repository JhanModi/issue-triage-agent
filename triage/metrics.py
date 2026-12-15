"""Metrics, added in the experiment where each one starts to matter.

Keep every function pure: gold and predictions in, a number out. Then each one
is easy to unit test, and a tested metric is the only kind you can trust.
"""

from collections.abc import Callable, Sequence
from typing import Any

# --- Experiment 1 ------------------------------------------------------------


def label_macro_f1(gold: Sequence[str], pred: Sequence[str]) -> float:
    """Macro-averaged F1 over type labels (sklearn f1_score, average="macro").

    Macro, not accuracy: otherwise the most common label hides everything else.
    """
    raise NotImplementedError


def duplicate_precision_recall(
    gold: Sequence[int | None], pred: Sequence[int | None]
) -> tuple[float, float]:
    """Precision: of the issues where the system named a duplicate, how often it was the right number.

    Recall: of the issues that really were duplicates, how often the system named the right number.
    A wrong number counts against both.
    """
    raise NotImplementedError


def missing_info_f1(gold: Sequence[list[str]], pred: Sequence[list[str]]) -> float:
    """Micro-F1 over (issue, missing field) pairs."""
    raise NotImplementedError


# --- Experiment 4 ------------------------------------------------------------


def invalid_citations(reply: str, allowed: set[int]) -> list[int]:
    """Issue numbers cited in `reply` (as #1234) that aren't in `allowed`.

    `allowed` = issue numbers the system actually got back from its tools, all
    opened before the issue being triaged. Anything else in the reply is made up.
    """
    raise NotImplementedError


# --- Every headline number ---------------------------------------------------


def bootstrap_ci(
    metric: Callable[[Sequence[Any], Sequence[Any]], float],
    gold: Sequence[Any],
    pred: Sequence[Any],
    n_resamples: int = 1000,
    alpha: float = 0.05,
    seed: int = 0,
) -> tuple[float, float]:
    """Confidence interval for `metric`, by resampling issues with replacement.

    Report it next to every headline number, and don't claim a win smaller than it.
    """
    raise NotImplementedError
