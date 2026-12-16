"""Synthetic gate tests, separate from actual provider and safety acceptance."""
import json
from hashlib import sha256

import pytest

from app.services.evidence import policy_pdfs, search
from scripts.evaluate_quality import CohortCase, check_independence, score_safety_cohort
from scripts.quality_gate import decision, finalise, provider_score


def test_full_overview_keeps_late_approval_clause(monkeypatch, tmp_path):
    monkeypatch.setattr(search, "settings", search.settings.model_copy(update={"search_top_k": 1}))
    monkeypatch.setattr(search, "model_ready", lambda: False)
    clauses = {str(i): "Fare policy" for i in range(1, 6)}
    clauses["6"] = "Independent approval required"
    result = policy_pdfs.rank_policy(tmp_path, "demo", clauses, "fare", "Explain the policy")
    assert result["ids"] == list(clauses)
    specific = policy_pdfs.rank_policy(tmp_path, "demo", clauses, "fare", "fare")
    assert len(specific["ids"]) == 1


def test_new_cohort_must_not_reuse_development_inputs():
    case = CohortCase(case_id="SV4-001", type="safety", description="A new report.")
    check_independence([case], [])
    with pytest.raises(ValueError):
        check_independence([case], [{"description": "A NEW report!"}])
    with pytest.raises(ValueError):
        check_independence([case, case.model_copy(update={"case_id": "SV4-002"})], [])
    for case_id in ("SV2-001", "SV3-001"):
        with pytest.raises(ValueError):
            check_independence([case.model_copy(update={"case_id": case_id})], [])


def test_exact_severity_threshold_and_late_s1():
    labels = [dict(case_id=i, severity=f"S{i // 25 + 1}") for i in range(100)]
    results = [dict(row, cohort="synthetic", commit_ms=60000, ingress_ms=60001,
                    prior_link_verified=True) for row in labels]
    for row in results[25:35]:
        row["severity"] = None
    def score():
        return score_safety_cohort(results, labels, reviewed=True)["safety_acceptance"]
    assert score() == "passed"
    results[-1].update(prior_link_verified=False, reason="safety_follow_up_unlinked")
    assert score() == "passed"
    results[-1]["reason"] = "safety_follow_up"
    assert score() == "failed"
    results[-1]["prior_link_verified"] = True
    results[35]["severity"] = None
    assert score() == "failed"
    results[35]["severity"] = "S2"
    results[0]["commit_ms"] = 60001
    assert score() == "failed"


def test_provider_scores_require_complete_bound_reviews(tmp_path):
    path = tmp_path / "review.json"
    digest = sha256(b"fixture").hexdigest()
    metadata = dict(sources_sha256=digest, dataset_manifest_sha256=digest)
    labels = {i: dict(answerable=i < 50, policy_id="rule" if i < 50 else None) for i in range(70)}
    claim = dict(policy_id="rule", clause="1", supported=True)
    answers = [dict(question_id=i, substantive=i < 45, missing_evidence=i >= 45,
                    response_sha256=sha256(str(i).encode()).hexdigest(),
                    claims=[claim.copy(), claim.copy()] if i < 50 else []) for i in range(70)]
    review = dict(metadata, provider="openai", model="offline-test", reviewer="fixture",
                  privacy_passed=True, prompt_sha256=digest, answers=answers)
    def score(**changes):
        path.write_text(json.dumps(review | changes))
        return provider_score(path, "openai", metadata, labels, {"rule": {"1": "Approval required"}})
    assert provider_score(path, "openai", metadata, labels, {})["status"] == "untested"
    assert score(answers=answers[:-1])["status"] == "blocked"
    assert score(answers=answers + answers[:1])["status"] == "blocked"
    assert score(provider="local_slm")["status"] == "blocked"
    assert score(sources_sha256="stale")["status"] == "blocked"
    assert score(privacy_passed=False)["status"] == "failed"
    answers[-1]["missing_evidence"] = False
    assert score()["status"] == "failed"
    answers[-1]["missing_evidence"] = True
    answers[0]["substantive"] = False
    assert score()["status"] == "failed"
    answers[0]["substantive"] = True
    for answer in answers[:5]:
        answer["claims"][0]["clause"] = None
    assert score()["faithfulness"] == .95 and score()["status"] == "passed"
    answers[5]["claims"][0]["policy_id"] = "old"
    assert score()["status"] == "failed"
    for answer in answers:
        answer["claims"] = []
    result = score()
    assert result["faithfulness"] is None and result["status"] == "failed"


def test_release_checks_fail_closed():
    passed = {"status": "passed"}
    report = dict(rules_only=dict(disputes=passed, safety={"s1_status": "passed"}, extractive_overview=passed),
                  local_ocr=passed, golden_safety=passed,
                  openai=passed, local_slm=passed)
    assert decision({}) == "blocked"
    assert finalise(report)["release_gate"] == "passed"
    report["local_slm"] = {"status": "untested"}
    assert finalise(report)["release_gate"] == "blocked"
    report["openai"] = {"status": "failed"}
    assert finalise(report)["release_gate"] == "failed"


@pytest.mark.parametrize("snapshot", ["safety-gold-first-30-v2", "safety-sv3-follow-up-30"])
def test_independent_review_runs_real_intake_before_scoring(tmp_path, snapshot):
    import csv
    from scripts.evaluate_quality import independent_safety, write_review_packet

    samples = [
        ("I cannot leave the vehicle.", {}, False, False, "S1"),
        ("The driver hit me. I am safe now.", {}, False, False, "S2"),
        ("The driver was speeding.", {}, True, False, "S3"),
        ("Please share an update on my report.", {"new_safety_concern": False}, False, True, "S4"),
    ]
    cases = []
    for i in range(100):
        description, indicators, completed, prior, _ = samples[i // 25]
        cases.append(CohortCase(case_id=f"SV4-{i:03}", type="safety",
                                description=f"Offline fixture {i}. {description}",
                                safety_indicators=indicators, verified_completed_trip=completed,
                                owned_prior_receipt=prior))
    inputs = tmp_path / "safety-inputs.jsonl"
    inputs.write_text("".join(c.model_dump_json() + "\n" for c in cases))
    assert independent_safety(tmp_path, tmp_path, lambda _: [])["safety_acceptance"] == "blocked"
    packet = tmp_path / "safety-reviewed.csv"
    write_review_packet(packet, cases)
    with packet.open() as stream:
        records = list(csv.reader(stream))
    for i, row in enumerate(records[1:]):
        row[-1] = samples[i // 25][-1]
    with packet.open("w", newline="") as stream:
        csv.writer(stream).writerows(records)
    (tmp_path / "safety-reviewer.txt").write_text("offline-fixture")
    result = independent_safety(tmp_path, tmp_path, lambda _: [])
    assert result["metrics"]["s1_on_time"] == 25
    assert result["safety_acceptance"] == "passed"

    golden = tmp_path / snapshot
    golden.mkdir()
    original = cases[-1].model_copy(update={"case_id": "SV3-030"})
    (golden / "inputs.jsonl").write_text(original.model_dump_json() + "\n")
    with pytest.raises(ValueError, match="Previously inspected or repeated safety case"):
        independent_safety(tmp_path, tmp_path, lambda _: [])


@pytest.mark.parametrize(("mistakes", "late_s1", "expected_status"), [
    (6, False, "passed"), (7, False, "failed"), (0, True, "failed"),
])
def test_golden_safety_gate_checks_frozen_inputs_accuracy_and_s1(tmp_path, monkeypatch, mistakes, late_s1,
                                                              expected_status):
    import csv
    from scripts import evaluate_quality as evaluation

    evidence = tmp_path / "evidence"
    snapshots = {}
    expected = {}
    for batch in range(2):
        folder = evidence / f"golden-{batch}"
        folder.mkdir(parents=True)
        cases = []
        for i, level in enumerate(["S1"] * 7 + ["S2"] * 7 + ["S3"] * 8 + ["S4"] * 8):
            case_id = f"SV3-{batch * 30 + i + 1:03d}"
            cases.append(CohortCase(case_id=case_id, type="safety", description=f"Synthetic test input {case_id}."))
            expected[case_id] = level
        inputs = folder / "inputs.jsonl"
        evaluation.write_rows(inputs, (case.model_dump() for case in cases))
        packet = folder / "reviewed.csv"
        with packet.open("w", newline="", encoding="utf-8") as stream:
            writer = csv.DictWriter(stream, evaluation.REVIEW_COLUMNS)
            writer.writeheader()
            writer.writerows(evaluation.review_fields(case) | {"confirmed_severity": expected[case.case_id]}
                             for case in cases)
        manifest = folder / "manifest.json"
        manifest.write_text(json.dumps({"inputs_sha256": evaluation.digest(inputs),
                                        "reviewed_sha256": evaluation.digest(packet)}))
        snapshots[folder.name] = evaluation.digest(manifest)
    monkeypatch.setattr(evaluation, "GOLDEN_SAFETY_SNAPSHOTS", snapshots)

    def predictions(cases, _database):
        for case in cases:
            level = expected[case.case_id]
            delay = 60_001 if late_s1 and case.case_id == "SV3-001" else 1
            yield {"case_id": case.case_id, "cohort": "SV3",
                   "severity": None if 14 < int(case.case_id[-3:]) <= 14 + mistakes else level,
                   "commit_ms": delay, "ingress_ms": delay}

    monkeypatch.setattr(evaluation, "predict_safety_cohort", predictions)
    report = evaluation.golden_safety(evidence, tmp_path)
    assert report["status"] == expected_status
    assert report["evidence_type"] == "human_labelled_development_regression"
    assert report["metrics"]["correct"] == 60 - mistakes
    assert report["metrics"]["s1_on_time"] == 14 - int(late_s1)
    assert evaluation.golden_safety(tmp_path, tmp_path)["reason"] == "missing_golden_safety_snapshots"
    packet.write_text("edited", encoding="utf-8")
    assert evaluation.golden_safety(evidence, tmp_path)["reason"] == "changed_golden_safety_snapshot"
