"""Check that release quality evidence can neither be missing nor invented."""

from argparse import Namespace
import json
import subprocess
import sys

import pytest

from ci import quality
from scripts.evaluation.evaluate_quality import score_policy
from scripts.evaluation.quality_gate import REQUIRED_CHECKS


def test_quality_blocks_a_missing_or_changed_manifest(tmp_path, monkeypatch):
    output = tmp_path / 'quality.json'
    monkeypatch.setattr(sys, 'argv', ['quality', 'replay', '--dataset', str(tmp_path), '--evidence-dir', str(tmp_path), '--output', str(output),
                                    '--manifest-sha256', '0' * 64])
    for manifest_exists in (False, True):
        if manifest_exists:
            (tmp_path / 'manifest.json').write_text('{}', encoding='utf-8')
        assert quality.main() == 1
        assert json.loads(output.read_text())['status'] == 'blocked'


@pytest.mark.parametrize(('incorrect', 'status'), [(0, 'passed'), (3, 'failed')])
def test_extractive_quality_checks_source_claims(incorrect, status):
    source = {'policy': {'1': 'Verified provision.'}}
    results = [({'citation': 'policy', 'claims': {'1': 'Invented provision.' if index < incorrect
                                                  else 'Verified provision.'}, 'missing_evidence': False},
                {'policy_id': 'policy', 'answerable': True}) for index in range(50)]
    results.extend([({'citation': None, 'claims': {}, 'missing_evidence': True},
                     {'policy_id': None, 'answerable': False})] * 20)
    score = score_policy(results, source)
    assert score['status'] == status
    assert score['supported'] == 50 - incorrect


def test_signature_binds_exact_commit_inputs_and_complete_checks(tmp_path, monkeypatch):
    args = Namespace(manifest_sha256="b" * 64, allow_documentation_only=False)
    monkeypatch.setattr(quality, "git", lambda *args: "a" * 40)
    monkeypatch.setattr(quality, "source_fingerprint", lambda: "c" * 64)
    for name in ("ATTESTATION", "SIGNATURE", "PUBLIC_KEY"):
        monkeypatch.delenv(f"RHC_QUALITY_{name}", raising=False)
    assert quality.verify(args)["reason"] == "missing_signed_quality_evidence"

    key = tmp_path / "quality-key"
    subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", str(key)], check=True)
    public = key.with_suffix(".pub").read_text().split()[:2]
    monkeypatch.setenv("RHC_QUALITY_PUBLIC_KEY", " ".join(public))

    report = {"schema": quality.ATTESTATION_SCHEMA, "commit": "a" * 40, "sources_sha256": "c" * 64,
              "dataset_manifest_sha256": args.manifest_sha256, "report_sha256": "d" * 64,
              "checks": dict.fromkeys(REQUIRED_CHECKS, "passed")}
    envelope = tmp_path / "quality.json"
    signature = envelope.with_suffix(".json.sig")

    def sign(summary):
        signature.unlink(missing_ok=True)
        envelope.write_bytes(quality.encoded(summary))
        subprocess.run(["ssh-keygen", "-Y", "sign", "-f", str(key), "-n", quality.NAMESPACE, str(envelope)],
                       check=True, capture_output=True)
        monkeypatch.setenv("RHC_QUALITY_ATTESTATION", json.dumps(summary, indent=2))
        monkeypatch.setenv("RHC_QUALITY_SIGNATURE", signature.read_text())

    sign(report)
    assert quality.verify(args)["status"] == "passed"
    monkeypatch.setenv("RHC_QUALITY_ATTESTATION", json.dumps(report | {"report_sha256": "e" * 64}))
    assert quality.verify(args)["reason"] == "invalid_attestation_signature"
    sign(report | {"schema": 1})
    assert quality.verify(args)["reason"] == "invalid_attestation_schema"
    for field, value in (("commit", "f" * 40), ("dataset_manifest_sha256", "f" * 64),
                         ("sources_sha256", "f" * 64)):
        sign(report | {field: value})
        assert quality.verify(args)["reason"] == "stale_or_mismatched_quality_evidence"
    sign(report | {"checks": {"ocr": "passed"}})
    assert quality.verify(args)["reason"] == "invalid_attestation_schema"
    for status in ("blocked", "failed"):
        sign(report | {"checks": report["checks"] | {"safety_golden": status}})
        assert quality.verify(args)["status"] == status


def test_signed_evidence_reuse_is_limited_to_documentation(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    quality.git("init", "-q")
    quality.git("config", "user.name", "Quality test")
    quality.git("config", "user.email", "quality-test@example.invalid")
    docs = tmp_path / "docs"
    docs.mkdir()
    doc = docs / "guide.md"
    doc.write_text("Original documentation.")
    quality.git("add", ".")
    quality.git("commit", "-qm", "Signed baseline")
    baseline = quality.git("rev-parse", "HEAD")

    doc.write_text("Updated documentation.")
    (tmp_path / "README.md").write_text("Overview.")
    quality.git("add", ".")
    quality.git("commit", "-qm", "Documentation change")
    candidate = quality.git("rev-parse", "HEAD")
    assert quality.documentation_only_since(baseline, candidate)
    assert not quality.documentation_only_since(candidate, baseline)
    assert not quality.documentation_only_since("f" * 40, candidate)

    manifest = "b" * 64
    monkeypatch.setattr(quality, "source_fingerprint", lambda: "c" * 64)
    monkeypatch.setattr(quality, "verify_signature", lambda *args: True)
    summary = {"schema": quality.ATTESTATION_SCHEMA, "commit": baseline, "sources_sha256": "c" * 64,
               "dataset_manifest_sha256": manifest, "report_sha256": "d" * 64,
               "checks": dict.fromkeys(REQUIRED_CHECKS, "passed")}
    monkeypatch.setenv("RHC_QUALITY_ATTESTATION", json.dumps(summary))
    monkeypatch.setenv("RHC_QUALITY_SIGNATURE", "test-signature")
    monkeypatch.setenv("RHC_QUALITY_PUBLIC_KEY", "ssh-ed25519 " + "A" * 68)
    args = Namespace(manifest_sha256=manifest, allow_documentation_only=False)
    assert quality.verify(args)["status"] == "blocked"
    args.allow_documentation_only = True
    result = quality.verify(args)
    assert result["status"] == "passed"
    assert result["commit"] == baseline
    assert result["verified_commit"] == candidate
    assert result["evidence_scope"] == "documentation_only"

    fixture = docs / "quality-labels.jsonl"
    fixture.write_text("{}\n")
    quality.git("add", ".")
    quality.git("commit", "-qm", "Evaluation data change")
    assert quality.verify(args)["status"] == "blocked"

    quality.git("rm", "docs/quality-labels.jsonl")
    quality.git("commit", "-qm", "Restore evaluation inputs")
    assert quality.verify(args)["status"] == "passed"

    quality.git("mv", "README.md", "overview.md")
    (tmp_path / "README.md").mkdir()
    (tmp_path / "README.md" / "application.py").write_text("Runtime input.")
    quality.git("add", ".")
    quality.git("commit", "-qm", "Replace root README with executable input directory")
    assert quality.verify(args)["status"] == "blocked"

    quality.git("rm", "-r", "README.md")
    quality.git("mv", "overview.md", "README.md")
    quality.git("commit", "-qm", "Restore root README")
    assert quality.verify(args)["status"] == "passed"

    quality.git("mv", "docs/guide.md", "application.py")
    quality.git("commit", "-qm", "Move documentation into an application path")
    assert quality.verify(args)["status"] == "blocked"
