"""Offline scoring regressions for RHC-029."""

import pytest

from scripts.evaluate_quality import linked, score_disputes, score_licences, score_safety


def test_fare_counts_amount_tolerance_and_unjustified_review():
    label = {"gt_decision": "refund", "amount": "10.00"}
    good = {"decision": "refund", "amount": "10.01", "currency": "USD"}
    wrong = {**good, "amount": "10.02"}
    review = {**good, "decision": "needs_review", "amount": None}
    result = score_disputes([(good, label)] * 39 + [(wrong, label)] * 10 + [(review, label)])
    assert (result["status"], result["correct"], result["correct_amounts"], result["reviews"]) == (
        "failed", 39, 39, 1)
    assert score_disputes([(good, label)])["status"] == "blocked"


def test_safety_recognition_and_timely_commit_are_separate():
    s1 = {"cohort": "fixture", "severity": "S1", "commit_ms": 10, "ingress_ms": 15}
    late = {**s1, "commit_ms": 60_001}
    result = score_safety([(s1, {"severity": "S1"})] * 24 + [(late, {"severity": "S1"})])
    assert (result["s1_recognized"], result["s1_on_time"], result["s1_status"]) == (25, 24, "failed")
    assert result["severity_status"] == "blocked"


def test_licence_precision_is_undefined_without_flags():
    clear = {"issues": [], "unavailable": False}
    result = score_licences([(clear, {"gt_decision": "expired"})] * 50)
    assert (result["status"], result["precision"], result["recall"]) == ("failed", None, 0)
    result = score_licences([({**clear, "unavailable": True}, {"gt_decision": "consistent"})] * 50)
    assert result["status"] == "blocked"


def test_scorer_rejects_missing_or_repeated_references():
    with pytest.raises(ValueError, match="references differ"):
        linked([{"case_id": "A"}], [{"case_id": "B"}], "case_id")
    with pytest.raises(ValueError, match="Duplicate evaluation reference"):
        linked([{"case_id": "A"}] * 2, [{"case_id": "A"}], "case_id")
