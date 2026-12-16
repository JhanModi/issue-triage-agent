import math

import pytest

from triage.metrics import (
    bootstrap_ci,
    duplicate_precision,
    duplicate_recall,
    invalid_citations,
    label_macro_f1,
    missing_info_f1,
)


def test_label_f1_is_perfect_and_skips_unlabeled_issues():
    assert label_macro_f1(["bug", "question", None], ["bug", "question", "enhancement"]) == 1.0


def test_label_f1_punishes_always_guessing_the_majority():
    # bug: precision 2/4, recall 1 -> F1 2/3. question and enhancement: 0. Macro: 2/9.
    score = label_macro_f1(["bug", "bug", "question", "enhancement"], ["bug"] * 4)
    assert score == pytest.approx(2 / 9)


def test_label_f1_counts_a_missing_prediction_as_wrong():
    assert label_macro_f1(["bug", "bug"], ["bug", None]) < 1.0


def test_duplicate_precision_and_recall():
    gold = [10, None, 20, None]
    pred = [10, 5, 99, None]  # right, false alarm, wrong number, correctly nothing
    assert duplicate_precision(gold, pred) == pytest.approx(1 / 3)
    assert duplicate_recall(gold, pred) == pytest.approx(1 / 2)


def test_duplicate_precision_is_nan_when_nothing_is_named():
    assert math.isnan(duplicate_precision([10, None], [None, None]))
    assert duplicate_recall([10, None], [None, None]) == 0.0


def test_missing_info_f1_is_micro_over_fields():
    gold = [["version"], ["version", "environment"], []]
    pred = [["version"], ["version"], ["error_output"]]  # tp 2, fn 1, fp 1
    assert missing_info_f1(gold, pred) == pytest.approx(4 / 6)


def test_invalid_citations_lists_each_made_up_number_once():
    assert invalid_citations("See #12 and #34, also #34 and #12", {12}) == [34]


def test_bootstrap_ci_brackets_the_estimate_and_is_repeatable():
    gold = ["bug"] * 30 + ["question"] * 20
    pred = ["bug"] * 25 + ["question"] * 15 + ["bug"] * 10
    point = label_macro_f1(gold, pred)
    low, high = bootstrap_ci(label_macro_f1, gold, pred, n_resamples=300)
    assert low <= point <= high
    assert (low, high) == bootstrap_ci(label_macro_f1, gold, pred, n_resamples=300)
