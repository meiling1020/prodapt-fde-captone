"""Replay protected quality inputs locally and verify signed results in CI."""

import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory

from scripts.evaluation.evaluate_quality import digest, run, source_fingerprint
from scripts.evaluation.quality_gate import REQUIRED_CHECKS, decision

NAMESPACE = "ridedesk-quality"
ATTESTATION_SCHEMA = 2
REVISION = re.compile(r"[a-f0-9]{40}")
DIGEST = re.compile(r"[a-f0-9]{64}")
PUBLIC_KEY = re.compile(r"ssh-ed25519 [A-Za-z0-9+/]{68}")


def encoded(summary):
    return (json.dumps(summary, sort_keys=True, separators=(",", ":")) + "\n").encode()


def git(*args):
    return subprocess.check_output(["git", *args], stderr=subprocess.DEVNULL, text=True).strip()


def clean_revision():
    if git("status", "--porcelain", "--untracked-files=all"):
        raise ValueError("Quality evidence requires a clean checkout")
    return git("rev-parse", "HEAD")


def summary_for(revision, report, report_bytes):
    return {
        "schema": ATTESTATION_SCHEMA,
        "commit": revision,
        "sources_sha256": report["sources_sha256"],
        "dataset_manifest_sha256": report["dataset_manifest_sha256"],
        "report_sha256": sha256(report_bytes).hexdigest(),
        "checks": report["checks"],
    }


def replay(args):
    manifest = args.dataset / "manifest.json"
    if not DIGEST.fullmatch(args.manifest_sha256) or not manifest.is_file() or digest(manifest) != args.manifest_sha256:
        return {"status": "blocked", "reason": "missing_or_changed_holdout_manifest"}

    revision = clean_revision() if args.attestation else None
    with TemporaryDirectory(prefix="capstone-quality-") as folder:
        report = run(args.dataset, Path(folder), local_ocr=True, verified_trips=True, evidence_dir=args.evidence_dir)

    if revision and revision != clean_revision():
        raise ValueError("Checkout changed during evaluation")
    report_bytes = (json.dumps(report, sort_keys=True, indent=2) + "\n").encode()
    if args.attestation:
        # Keep the envelope separate. The detailed report stays in the private workspace.
        with args.attestation.open("xb") as stream:
            stream.write(encoded(summary_for(revision, report, report_bytes)))
    return report | {"status": report["release_gate"]}


def verify_signature(summary, signature, public_key):
    with TemporaryDirectory(prefix="capstone-quality-verify-") as folder:
        allowed = Path(folder) / "allowed-signers"
        detached = Path(folder) / "quality.sig"
        allowed.write_text(f"{NAMESPACE} {public_key}\n", encoding="ascii")
        detached.write_text(signature.strip() + "\n", encoding="ascii")
        verified = subprocess.run(
            ["ssh-keygen", "-Y", "verify", "-f", str(allowed), "-I", NAMESPACE, "-n",
             NAMESPACE, "-s", str(detached)],
            input=encoded(summary), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=5,
        )
    return verified.returncode == 0


def documentation_only_since(signed_commit, candidate):
    """Compare tracked trees so changes outside the Markdown allowlist need fresh evidence."""
    ancestor = subprocess.run(["git", "merge-base", "--is-ancestor", signed_commit, candidate],
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=5)
    if ancestor.returncode or git("status", "--porcelain", "--untracked-files=all"):
        return False
    changed = subprocess.check_output(
        ["git", "diff", "--name-only", "-z", "--no-ext-diff", "--no-textconv", "--no-renames",
         "--ignore-submodules=none", signed_commit, candidate, "--"],
        stderr=subprocess.DEVNULL, timeout=10,
    )
    return all(path == b"README.md" or (path.startswith(b"docs/") and path.endswith(b".md"))
               for path in changed.split(b"\0") if path)


def verify(args):
    raw = os.environ.get("RHC_QUALITY_ATTESTATION", "")
    signature = os.environ.get("RHC_QUALITY_SIGNATURE", "")
    public_key = os.environ.get("RHC_QUALITY_PUBLIC_KEY", "").strip()
    if not raw or not signature or not public_key or not args.manifest_sha256:
        return {"status": "blocked", "reason": "missing_signed_quality_evidence"}
    if len(raw) > 4096 or len(signature) > 1024 or not PUBLIC_KEY.fullmatch(public_key):
        return {"status": "blocked", "reason": "invalid_attestation_or_key"}
    summary = json.loads(raw)
    if not isinstance(summary, dict) or summary.keys() != {
        "schema", "commit", "sources_sha256", "dataset_manifest_sha256", "report_sha256", "checks",
    }:
        return {"status": "blocked", "reason": "invalid_attestation_schema"}
    checks = summary["checks"]
    if (type(summary["schema"]) is not int or summary["schema"] != ATTESTATION_SCHEMA
            or not REVISION.fullmatch(summary["commit"])
            or not all(DIGEST.fullmatch(summary[key]) for key in
                       ("sources_sha256", "dataset_manifest_sha256", "report_sha256"))
            or not isinstance(checks, dict) or checks.keys() != REQUIRED_CHECKS
            or any(status not in ("passed", "failed", "blocked", "untested") for status in checks.values())):
        return {"status": "blocked", "reason": "invalid_attestation_schema"}
    if not verify_signature(summary, signature, public_key):
        return {"status": "blocked", "reason": "invalid_attestation_signature"}
    if (summary["sources_sha256"] != source_fingerprint()
            or summary["dataset_manifest_sha256"] != args.manifest_sha256):
        return {"status": "blocked", "reason": "stale_or_mismatched_quality_evidence"}
    candidate = git("rev-parse", "HEAD")
    scope = "exact_commit"
    if summary["commit"] != candidate:
        if not args.allow_documentation_only or not documentation_only_since(summary["commit"], candidate):
            return {"status": "blocked", "reason": "stale_or_mismatched_quality_evidence"}
        scope = "documentation_only"
    return summary | {"status": decision(checks), "verified_commit": candidate, "evidence_scope": scope}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    local = commands.add_parser("replay", help="Run the evaluator locally against protected inputs")
    local.add_argument("--dataset", required=True, type=Path)
    local.add_argument("--evidence-dir", required=True, type=Path)
    local.add_argument("--attestation", type=Path, help="Write an unsigned aggregate from a clean checkout")
    hosted = commands.add_parser("verify", help="Verify the signed aggregate for the checked-out commit")
    hosted.add_argument("--allow-documentation-only", action="store_true",
                        help="Reuse evidence from a signed ancestor if only approved Markdown paths differ")
    for command in (local, hosted):
        command.add_argument("--manifest-sha256", default="")
        command.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    try:
        result = (replay if args.command == "replay" else verify)(args)
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as error:
        result = {"status": "blocked", "reason": type(error).__name__}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    # The report hash binds the exact bytes produced by replay.
    report = {key: value for key, value in result.items() if key != "status"} if "release_gate" in result else result
    args.output.write_text(json.dumps(report, sort_keys=True, indent=2) + "\n", encoding="utf-8")
    print(f"quality={result['status']}")
    for name, status in result.get("checks", {}).items():
        print(f"{name}={status}")
    if "reason" in result:
        print(f"reason={result['reason']}")
    return int(result["status"] != "passed")


if __name__ == "__main__":
    raise SystemExit(main())
