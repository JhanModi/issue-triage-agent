"""Metrics, added in the experiment where each one starts to matter.

Every function is pure: gold and predictions in, a number out. Each one has a
test in tests/test_metrics.py, because an untested metric can't be trusted.

A metric returns nan when it's undefined, e.g. duplicate precision for a system
that never names a duplicate. nan means "no evidence", not zero.
"""

import math
import re
from collections.abc import Callable, Sequence
from typing import Any

import numpy as np

from triage.schema import LABELS

# --- Experiment 1 ------------------------------------------------------------


def label_macro_f1(gold: Sequence[str | None], pred: Sequence[str | None]) -> float:
    """Macro-averaged F1 over the type labels present in gold.

    Issues whose gold label is None (no single type) are skipped. A missing
    prediction (None) counts as wrong. Macro, not accuracy: otherwise the most
    common label hides everything else.
    """
    pairs = [(g, p) for g, p in zip(gold, pred) if g is not None]
    if not pairs:
        return math.nan
    present = [label for label in LABELS if any(g == label for g, _ in pairs)]
    f1s = []
    for label in present:
        tp = sum(g == label and p == label for g, p in pairs)
        fp = sum(g != label and p == label for g, p in pairs)
        fn = sum(g == label and p != label for g, p in pairs)
        f1s.append(2 * tp / (2 * tp + fp + fn))
    return sum(f1s) / len(f1s)


def duplicate_precision(gold: Sequence[int | None], pred: Sequence[int | None]) -> float:
    """Of the issues where the system named a duplicate, how often it was the right number."""
    named = [(g, p) for g, p in zip(gold, pred) if p is not None]
    if not named:
        return math.nan
    return sum(g == p for g, p in named) / len(named)


def duplicate_recall(gold: Sequence[int | None], pred: Sequence[int | None]) -> float:
    """Of the issues that really were duplicates, how often the system named the right number.

    A wrong number counts against both precision and recall.
    """
    actual = [(g, p) for g, p in zip(gold, pred) if g is not None]
    if not actual:
        return math.nan
    return sum(g == p for g, p in actual) / len(actual)


def missing_info_f1(gold: Sequence[list[str]], pred: Sequence[list[str]]) -> float:
    """Micro-F1 over (issue, missing field) pairs."""
    tp = fp = fn = 0
    for g, p in zip(gold, pred):
        g, p = set(g), set(p)
        tp += len(g & p)
        fp += len(p - g)
        fn += len(g - p)
    if tp + fp + fn == 0:
        return math.nan
    return 2 * tp / (2 * tp + fp + fn)


# --- Experiment 4 ------------------------------------------------------------


def invalid_citations(reply: str, allowed: set[int]) -> list[int]:
    """Issue numbers cited in `reply` (as #1234) that aren't in `allowed`.

    `allowed` = issue numbers the system actually got back from its tools, all
    opened before the issue being triaged. Anything else in the reply is made up.
    """
    cited = dict.fromkeys(int(n) for n in re.findall(r"#(\d+)\b", reply or ""))
    return [n for n in cited if n not in allowed]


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
    rng = np.random.default_rng(seed)
    n = len(gold)
    values = []
    for _ in range(n_resamples):
        idx = rng.integers(0, n, n)
        value = metric([gold[i] for i in idx], [pred[i] for i in idx])
        if not math.isnan(value):
            values.append(value)
    if not values:
        return math.nan, math.nan
    low, high = np.percentile(values, [100 * alpha / 2, 100 * (1 - alpha / 2)])
    return float(low), float(high)


def paired_bootstrap(
    metric: Callable[[Sequence[Any], Sequence[Any]], float],
    gold: Sequence[Any],
    pred_a: Sequence[Any],
    pred_b: Sequence[Any],
    n_resamples: int = 1000,
    alpha: float = 0.05,
    seed: int = 0,
) -> tuple[float, float, float]:
    """How much system B beats system A on the same issues: metric(B) - metric(A), with an interval.

    Each resample draws the same issues for both systems, so luck they share (which issues
    happen to be easy) cancels out. Use it when the two systems' own intervals overlap: if this
    interval excludes 0, the difference is real.
    """
    rng = np.random.default_rng(seed)
    n = len(gold)
    diffs = []
    for _ in range(n_resamples):
        idx = rng.integers(0, n, n)
        g = [gold[i] for i in idx]
        diff = metric(g, [pred_b[i] for i in idx]) - metric(g, [pred_a[i] for i in idx])
        if not math.isnan(diff):
            diffs.append(diff)
    point = metric(gold, pred_b) - metric(gold, pred_a)
    if not diffs:
        return point, math.nan, math.nan
    low, high = np.percentile(diffs, [100 * alpha / 2, 100 * (1 - alpha / 2)])
    return point, float(low), float(high)
