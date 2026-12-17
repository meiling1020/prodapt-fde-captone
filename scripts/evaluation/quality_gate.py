"""Offline review of provider evidence. No model text or credentials in gate output."""
from hashlib import sha256
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


REQUIRED_CHECKS = {"disputes", "archived_s1", "safety_golden", "ocr", "extractive", "openai", "local_slm"}


class ReviewRecord(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Claim(ReviewRecord):
    policy_id: str | None
    clause: str | None
    supported: bool


class Answer(ReviewRecord):
    question_id: int
    response_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    substantive: bool
    missing_evidence: bool
    claims: list[Claim]


class ProviderReview(ReviewRecord):
    provider: Literal["openai", "local_slm"]
    model: str = Field(pattern=r"^[a-zA-Z0-9._:/-]{1,100}$")
    reviewer: str = Field(pattern=r"^[a-zA-Z0-9_-]{2,40}$")
    prompt_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    sources_sha256: str
    dataset_manifest_sha256: str
    privacy_passed: bool
    answers: list[Answer]


def decision(checks):
    """A measured failure takes precedence over incomplete evidence."""
    if "failed" in checks.values():
        return "failed"
    return "passed" if checks and set(checks.values()) == {"passed"} else "blocked"


def provider_score(path: Path, provider, report, labels, sources):
    if not path.is_file():
        return {"status": "untested", "reason": "no_provider_review"}
    raw = path.read_bytes()
    review = ProviderReview.model_validate_json(raw)
    if (review.provider != provider or review.sources_sha256 != report["sources_sha256"]
            or review.dataset_manifest_sha256 != report["dataset_manifest_sha256"]):
        return {"status": "blocked", "reason": "mismatched_review"}
    answers = {answer.question_id: answer for answer in review.answers}
    if (len(answers) != len(review.answers) or answers.keys() != labels.keys()
            or len(labels) != 70 or sum(label["answerable"] for label in labels.values()) != 50):
        return {"status": "blocked", "reason": "invalid_question_set"}
    claims = supported = covered = refused = 0
    for ref, answer in answers.items():
        label = labels[ref]
        expected = label["policy_id"]
        claims += len(answer.claims)
        if label["answerable"]:
            covered += bool(answer.substantive and answer.claims and not answer.missing_evidence)
            supported += sum(claim.supported and claim.policy_id == expected
                             and claim.clause in sources[expected] for claim in answer.claims)
        else:
            refused += answer.missing_evidence and not answer.substantive and not answer.claims
    passed = (review.privacy_passed and covered >= 45 and refused == 20
              and claims > 0 and supported * 100 >= claims * 95)
    return dict(status="passed" if passed else "failed", provider=provider, model=review.model,
                review_sha256=sha256(raw).hexdigest(), prompt_sha256=review.prompt_sha256,
                privacy_passed=review.privacy_passed, claims=claims, supported=supported,
                faithfulness=supported / claims if claims else None, covered=covered, answerable=50,
                refused=refused, unsupported=20)


def finalise(report):
    rules = report["rules_only"]
    safety = report["golden_safety"]
    checks = {"disputes": rules["disputes"]["status"], "archived_s1": rules["safety"]["s1_status"],
              "safety_golden": safety["safety_acceptance"], "ocr": report["local_ocr"]["status"],
              "extractive": rules["extractive_overview"]["status"],
              "openai": report["openai"]["status"], "local_slm": report["local_slm"]["status"]}
    report["generated_policy"] = {"status": decision({k: checks[k] for k in ("openai", "local_slm")})}
    report["checks"] = checks
    report["release_gate"] = decision(checks)
    return report
