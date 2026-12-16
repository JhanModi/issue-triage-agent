import pytest

from triage.evaluate import score
from triage.schema import GoldLabel, RunRecord, TriageResult


def test_score_counts_crashes_as_wrong_answers():
    gold = [
        GoldLabel(number=1, label="bug", duplicate_of=None, missing=["version"], split="dev"),
        GoldLabel(number=2, label="question", duplicate_of=7, split="dev"),
    ]
    records = [
        RunRecord(system="t", issue_number=1, result=TriageResult(label="bug", missing=["version"]),
                  latency_s=1.0, llm_calls=2, input_tokens=100, output_tokens=10),
        RunRecord(system="t", issue_number=2, error="ValueError: boom", latency_s=3.0),
    ]
    s = score(records, gold)
    assert s["label_f1"] == pytest.approx(0.5)  # bug right; question missed
    assert s["dup_recall"] == 0.0  # the crash never named #7
    assert s["missing_f1"] == 1.0
    assert s["error_rate"] == 0.5
    assert s["median_latency_s"] == 2.0
    assert s["avg_input_tokens"] == 50
    assert s["label_f1_lo"] <= s["label_f1"] <= s["label_f1_hi"]
