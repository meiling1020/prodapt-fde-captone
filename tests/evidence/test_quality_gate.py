"""Synthetic gate tests, separate from actual provider and safety acceptance."""
import json
from hashlib import sha256

import pytest

from app.services.evidence import policy_pdfs, search
from ci import release
from scripts.evaluation.evaluate_quality import CohortCase, check_independence, score_safety_cohort
from scripts.evaluation.quality_gate import decision, finalise, provider_score


def test_full_overview_keeps_late_approval_clause(monkeypatch, tmp_path):
    monkeypatch.setattr(search, "settings", search.settings.model_copy(update={"top_k": 1}))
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


def test_release_checks_fail_closed(monkeypatch, tmp_path):
    passed = {"status": "passed"}
    report = dict(rules_only=dict(disputes=passed, safety={"s1_status": "passed"}, extractive_overview=passed),
                  local_ocr=passed, golden_safety={"safety_acceptance": "passed"},
                  openai=passed, local_slm=passed)
    assert decision({}) == "blocked"
    report["independent_safety"] = {"safety_acceptance": "blocked"}
    assert finalise(report)["release_gate"] == "passed"
    report["golden_safety"]["safety_acceptance"] = "blocked"
    assert finalise(report)["release_gate"] == "blocked"
    report["golden_safety"]["safety_acceptance"] = "passed"
    assert finalise(report)["release_gate"] == "passed"
    monkeypatch.setattr(release, "execute", lambda *args: 0)
    path = tmp_path / "quality.json"
    path.write_text(json.dumps(report))
    assert release.quality(tmp_path, tmp_path)["status"] == "passed"
    del report["checks"]["safety_golden"]
    path.write_text(json.dumps(report))
    assert release.quality(tmp_path, tmp_path)["status"] == "failed"
    report["local_slm"] = {"status": "untested"}
    assert finalise(report)["release_gate"] == "blocked"
    report["openai"] = {"status": "failed"}
    assert finalise(report)["release_gate"] == "failed"


@pytest.mark.parametrize("snapshot", ["safety-gold-first-30-v2", "safety-sv3-follow-up-30"])
def test_independent_review_runs_real_intake_before_scoring(tmp_path, snapshot):
    import csv
    from scripts.evaluation.evaluate_quality import independent_safety, write_review_packet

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


def test_golden_threshold_and_complete_s1_requirement():
    from scripts.evaluation.evaluate_quality import GOLDEN_COUNTS

    levels = [level for level, count in GOLDEN_COUNTS.items() for _ in range(count)]
    labels = [dict(case_id=i, severity=level) for i, level in enumerate(levels)]
    predictions = [dict(row, cohort="golden", commit_ms=60000, ingress_ms=60001,
                        prior_link_verified=True) for row in labels]

    def score():
        return score_safety_cohort(predictions, labels, reviewed=True,
                                   expected_counts=GOLDEN_COUNTS)["safety_acceptance"]

    for row in predictions[14:20]:
        row["severity"] = "S3"
    assert score() == "passed"  # 54/60, including all 14 S1 receipts at the deadline
    predictions[20]["severity"] = "S3"
    assert score() == "failed"
    for row in predictions[14:21]:
        row["severity"] = "S2"
    predictions[0]["severity"] = "S2"
    assert score() == "failed"
    predictions[0].update(severity="S1", commit_ms=60001)
    assert score() == "failed"
    predictions.pop()
    labels.pop()
    assert score() == "blocked"


def test_golden_batches_are_pinned_and_scored_after_prediction(tmp_path, monkeypatch):
    import csv
    from scripts.evaluation import evaluate_quality as quality

    assert quality.golden_safety(tmp_path, tmp_path)["safety_acceptance"] == "blocked"
    batches = []
    levels = [s for s, n in quality.GOLDEN_COUNTS.items() for _ in range(n)]
    for i in range(2):
        folder = tmp_path / str(i)
        folder.mkdir()
        inputs, labels = folder / "inputs.jsonl", folder / "reviewed.csv"
        cases = [CohortCase(case_id=f"SV3-{j:03}", type="safety", description=f"Example {j}")
                 for j in range(i * 30, i * 30 + 30)]
        inputs.write_text("".join(case.model_dump_json() + "\n" for case in cases))
        with labels.open("w", newline="") as stream:
            writer = csv.DictWriter(stream, quality.REVIEW_COLUMNS)
            writer.writeheader()
            for j, case in enumerate(cases):
                writer.writerow(dict(quality.review_fields(case), confirmed_severity=levels[i * 30 + j]))
        batches.append((folder.name, quality.digest(inputs), quality.digest(labels)))
    monkeypatch.setattr(quality, "GOLDEN_BATCHES", batches)

    def predict(cases, database):
        assert len(cases) == 60
        for case, level in zip(cases, levels, strict=True):
            yield dict(case_id=case.case_id, severity=level, cohort="golden", prior_link_verified=True,
                       commit_ms=10, ingress_ms=12)

    monkeypatch.setattr(quality, "predict_safety_cohort", predict)
    assert quality.golden_safety(tmp_path, tmp_path)["safety_acceptance"] == "passed"
    other = tmp_path / "retry"
    other.mkdir()
    labels.write_text("altered")
    assert quality.golden_safety(tmp_path, other)["reason"] == "golden_label_mismatch"
    inputs.write_text("altered")
    assert quality.golden_safety(tmp_path, other)["reason"] == "golden_input_mismatch"
