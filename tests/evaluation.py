"""Offline scoring regressions for RHC-029."""

import pytest

from scripts.evaluation.evaluate_quality import (
    CohortCase, linked, reviewed_labels, score_disputes, score_licences, score_safety,
    score_safety_cohort, write_review_packet,
)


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


def test_fresh_cohort_draft_cannot_pass_safety_acceptance():
    labels = [{"case_id": f"SV2-{number:03d}", "severity": f"S{(number - 1) // 25 + 1}"}
              for number in range(1, 101)]
    predictions = [dict(row, cohort="safety-v2", commit_ms=10, ingress_ms=12,
                        prior_link_verified=row["severity"] == "S4") for row in labels]
    assert score_safety_cohort(predictions, labels, reviewed=False)["safety_acceptance"] == "blocked"
    assert score_safety_cohort(predictions, labels, reviewed=True)["safety_acceptance"] == "passed"
    predictions[-1]["prior_link_verified"] = False
    assert score_safety_cohort(predictions, labels, reviewed=True)["safety_acceptance"] == "failed"


def test_fresh_cohort_rejects_unconfirmed_or_changed_review_data(tmp_path):
    case = CohortCase(case_id="SV2-001", type="safety", description="Synthetic safety report.")
    draft = tmp_path / "review.csv"
    write_review_packet(draft, [case])
    packet = draft.read_text(encoding="utf-8")
    with pytest.raises(ValueError, match="unconfirmed severity"):
        list(reviewed_labels(draft, [case]))

    filled = tmp_path / "filled.csv"
    filled.write_text(packet.removesuffix("\n") + "S2\n", encoding="utf-8")
    assert list(reviewed_labels(filled, [case])) == [{"case_id": case.case_id, "severity": "S2"}]
    with pytest.raises(ValueError, match="altered inputs"):
        list(reviewed_labels(filled, [case.model_copy(update={"description": "Altered review input."})]))


def test_scoring_rechecks_content_and_citation_against_numbered_pdf():
    from scripts.evaluation.evaluate_quality import numbered_clauses, score_policy

    clauses = numbered_clauses("Title 1. Verify the\ncharge. 2. Seek approval.")
    assert clauses == {"1": "Verify the charge.", "2": "Seek approval."}
    with pytest.raises(ValueError):
        numbered_clauses("1. First 1. Duplicate")
    sources = {"a": clauses}
    answer = dict(claims=clauses, citation="a", missing_evidence=False)
    missing = dict(claims={}, citation=None, missing_evidence=True)
    yes = dict(answerable=True, policy_id="a")
    no = dict(answerable=False, policy_id=None)
    cases = [(answer, yes)] * 50 + [(missing, no)] * 20
    assert score_policy(cases, sources)["status"] == "passed"
    assert score_policy(cases[:-1] + [(answer, no)], sources)["status"] == "failed"
    assert score_policy([(missing, yes)] * 50 + cases[50:], sources)["faithfulness"] is None
    for change in ({"citation": None}, {"citation": "old"}, {"claims": {"1": "Seek approval."}},
                   {"claims": {"1": "Invented."}}):
        result = score_policy([({**answer, **change}, yes)] * 50 + cases[50:], sources)
        assert result["status"] == "failed" and result["supported"] == 0
    partial = {**answer, "claims": {"1": "Verify the charge."}}
    result = score_policy([(partial, yes)] * 50 + cases[50:], sources)
    assert result["faithfulness"] == 1 and result["correct_answers"] == 0
