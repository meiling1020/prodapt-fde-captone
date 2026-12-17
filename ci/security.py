"""Run six local release checks and write sanitised, build-scoped JSON reports."""

import argparse
import hashlib
import json
import os
import re
import sqlite3
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from tempfile import TemporaryDirectory

from smoke import ROOT, build_inputs

BANDIT = "bandit==1.9.4"
PIP_AUDIT = "pip-audit==2.10.1"
DETECTOR = "detect-secrets==1.5.0"
REVIEWED = ROOT / "ci/security-reviewed.json"
FRONTEND = ROOT / "frontend"
SINKS = (
    "model_prompts_and_responses", "embedding_inputs_and_vector_payloads", "logs_traces_and_errors",
)
ACCESS = {
    "NEG-01": ("neg01", "403", "AuditEvent access_denied:restricted_location"),
    "NEG-02": ("neg02", "404", "AccessAudit ownership_check_failed (trip and earnings)"),
    "NEG-03": ("neg03", "404 / MCP denial", "AccessAudit assignment_check_failed and denied ToolAudit rows"),
    "NEG-04": ("neg04", "403", "AuditEvent access_denied:unsupported_question"),
    "NEG-05": ("neg05", "401", "AccessAudit invalid_session"),
    "NEG-06": ("neg06", "403", "RevealAudit denied (phone and licence)"),
    "NEG-07": ("neg07", "403", "AccessAudit permission_required"),
    "NEG-08": ("[neg08]", "403", "ActionAudit decision_denied:independent_approver_required"),
    "NEG-09": ("[neg09]", "403", "ActionAudit decision_denied:approval_grant_required"),
}
IMAGE_TESTS = (
    "tests/security/test_privacy.py::test_each_sensitive_region_is_obscured",
    "tests/security/test_privacy.py::test_image_export_fails_closed",
    "tests/reviews/test_compliance.py::test_masked_preview_permissions_and_portrait",
    "tests/reviews/test_compliance.py::test_mcp_document_binding_and_live_recheck",
    "tests/reviews/test_review_screens.py::test_licence_images_are_assigned_and_audited",
    "tests/reviews/test_review_screens.py::test_changed_previous_licence_blocks_both_images",
)
UNSAFE_RENDERING = re.compile(r"dangerouslySetInnerHTML\b|\b(?:eval|Function)\s*\(|\.innerHTML\s*=")
LOW_DISPOSITIONS = {
    ("backend/app/services/evidence/search.py", "B110"): "Vector errors fall back to scoped lexical results. Raw errors stay out of logs.",
    ("backend/app/tools/licence_documents.py", "B404"): "Local OCR worker uses a fixed executable and script.",
    ("backend/app/tools/licence_documents.py", "B603"): "OCR receives the cropped image on stdin. No shell or request-supplied arguments.",
}


def run(args, cwd=ROOT):
    # Scanner output can contain source or private values. Only emit selected report fields.
    env = {**os.environ, "UV_TOOL_DIR": str(ROOT / ".runtime/security-tools"),
           "UV_CACHE_DIR": str(ROOT / ".runtime/uv-cache"), "npm_config_cache": str(ROOT / ".runtime/npm-cache")}
    return subprocess.run(args, cwd=cwd, env=env, capture_output=True, text=True, timeout=180)


def scanner(package, *args):
    # Install the pinned scanner separately from the application's dependencies.
    offline = [] if os.environ.get("CAPSTONE_SECURITY_ONLINE_TOOLS") == "1" else ["--offline"]
    return run(["uv", "tool", "run", "--isolated", *offline, "--from", package, package.split("==")[0], *args])


def payload(result, member):
    if result.returncode not in (0, 1):
        raise ValueError("scanner failed")
    report = json.loads(result.stdout)
    if not isinstance(report, dict) or member not in report:
        raise ValueError("scanner report missing")
    return report


def project_files():
    # Runtime data, installed packages, private .env files and build output stay out of both scans and hashes.
    roots = (".github/workflows", "frontend/src", "frontend/public", "frontend/scripts", "frontend/tests", "ci", "data/samples")
    extensions = {".py", ".js", ".jsx", ".mjs", ".ts", ".tsx", ".css", ".json", ".txt", ".html", ".jpg", ".png", ".svg", ".yml", ".yaml"}
    config = [".env.example", "frontend/index.html", "frontend/package.json", "frontend/package-lock.json",
              "frontend/tsconfig.json", "frontend/vite.config.ts"]
    return sorted(set(build_inputs()) | {ROOT / name for name in config} | {
        path for directory in roots for path in (ROOT / directory).rglob("*")
        if path.is_file() and path.suffix in extensions
    })


def static_analysis(_files, _temp):
    result = payload(scanner(BANDIT, "-r", "backend/app", "-f", "json", "-q"), "results")
    findings = []
    for item in result["results"]:
        path, rule = item["filename"], item["test_id"]
        findings.append({"path": path, "line": item["line_number"], "rule": rule,
                         "severity": item["issue_severity"],
                         "disposition": LOW_DISPOSITIONS.get((path, rule), "unreviewed")})
    for path in sorted((FRONTEND / "src").rglob("*")):
        if path.suffix in {".js", ".jsx", ".ts", ".tsx"}:
            findings.extend({"path": path.relative_to(ROOT).as_posix(), "line": number,
                             "rule": "unsafe-rendering-sink", "severity": "HIGH", "disposition": "unreviewed"}
                            for number, line in enumerate(path.read_text().splitlines(), 1)
                            if UNSAFE_RENDERING.search(line))
    blocked = any(item["severity"] != "LOW" for item in findings)
    status = "blocked" if result["errors"] else ("failed" if blocked else "passed")
    return status, {"findings": findings, "scan_errors": len(result["errors"]),
                    "policy": "Any medium/high finding blocks. Review low findings in the evidence notes."}


def dependencies(_files, temp):
    requirements = temp / "resolved.txt"
    exported = run(["uv", "export", "--project", "backend", "--locked", "--offline", "--all-extras",
                    "--no-emit-project", "--no-hashes", "--output-file", str(requirements)])
    if exported.returncode:
        raise ValueError("lockfile export failed")
    # Keep results for each ecosystem even if its counterpart is unavailable.
    details = {}
    try:
        report = payload(scanner(PIP_AUDIT, "--disable-pip", "--no-deps", "--progress-spinner", "off",
                                 "--timeout", "12", "-r", str(requirements), "-f", "json"), "dependencies")
        findings = {}
        skipped = []
        for package in report["dependencies"]:
            for advisory in package.get("vulns", []):
                key = (package["name"], package["version"], advisory["id"])
                fixes = advisory["fix_versions"]
                findings[key] = dict(package=key[0], version=key[1], advisory=key[2], aliases=advisory["aliases"],
                                     fixes=fixes, disposition="unresolved" if fixes else "no fixed version reported")
            if package.get("skip_reason"):
                skipped.append(package["name"])
        count = len(report["dependencies"])
        status = "failed" if findings else ("blocked" if skipped or not count else "passed")
        details["backend"] = dict(status=status, packages=count, skipped=skipped, findings=list(findings.values()))
    except (ValueError, KeyError, OSError, subprocess.TimeoutExpired):
        details["backend"] = {"status": "blocked", "reason": "Backend advisory scan unavailable"}
    try:
        report = payload(run(["npm", "audit", "--json", "--fetch-retries=0"], FRONTEND), "vulnerabilities")
        lock = json.loads((FRONTEND / "package-lock.json").read_text())["packages"]
        findings = [
            {"package": name, "versions": sorted({lock[node]["version"] for node in item["nodes"]}),
             "severity": item["severity"], "advisories": [entry["url"] for entry in item["via"] if isinstance(entry, dict)],
             "via_dependencies": [entry for entry in item["via"] if isinstance(entry, str)],
             "fix_available": bool(item["fixAvailable"]), "disposition": "unresolved"}
            for name, item in report["vulnerabilities"].items()
        ]
        details["frontend"] = dict(status="failed" if findings else "passed", findings=findings,
                                   packages=report["metadata"]["dependencies"]["total"],
                                   npm_version=run(["npm", "--version"], FRONTEND).stdout.strip())
    except (ValueError, KeyError, OSError, subprocess.TimeoutExpired):
        details["frontend"] = {"status": "blocked", "reason": "Frontend advisory scan unavailable"}
    statuses = {item["status"] for item in details.values()}
    return next(status for status in ("failed", "blocked", "passed") if status in statuses), details


def secrets_scan(files, _temp):
    # Detect-secrets defaults to tracked files. An explicit scope also covers an uncommitted increment.
    # The review file contains only line digests and dispositions. It is still hashed into the build ID.
    paths = [path.relative_to(ROOT).as_posix() for path in files
             if path != REVIEWED and path.suffix not in {".jpg", ".png", ".pdf"}]
    report = payload(scanner(DETECTOR, "scan", "--", *paths), "results")
    reviewed = json.loads(REVIEWED.read_text())
    findings = []
    for path, matches in report["results"].items():
        lines = (ROOT / path).read_text().splitlines()
        for match in matches:
            number = match["line_number"]
            # Approve only the exact previously reviewed source line and rule.
            key = hashlib.sha256(lines[number - 1].encode()).hexdigest()
            reason = reviewed.get(path, {}).get(match["type"], {}).get(key)
            findings.append({"path": path, "line": number, "rule": match["type"],
                             "disposition": reason or "unreviewed"})
    status = "failed" if any(item["disposition"] == "unreviewed" for item in findings) else "passed"
    return status, {"files": len(paths), "findings": findings}


def test_result(temp, tests):
    xml = temp / "pytest.xml"
    xml.unlink(missing_ok=True)
    result = run([sys.executable, "-m", "pytest", "-c", "backend/pyproject.toml", "-q", "-W", "error",
                  "-o", "junit_family=xunit1", "--junitxml", str(xml), *tests])
    # Copy testcase names and counts only. Keep raw failures and fixture values out of evidence.
    cases = ET.parse(xml).findall(".//testcase")
    checks = [{"name": case.attrib["name"],
               "status": "failed" if case.find("failure") is not None or case.find("error") is not None
               else "blocked" if case.find("skipped") is not None else "passed"} for case in cases]
    status = "failed" if result.returncode == 1 else "blocked" if result.returncode or not cases else "passed"
    if any(check["status"] == "blocked" for check in checks) and status == "passed":
        status = "blocked"
    return status, checks, cases


def leakage(_files, temp):
    status, tests, cases = test_result(temp, ["tests/security/test_sinks.py", "tests/security/test_guardrails.py"])
    counts = {item.attrib["name"]: int(item.attrib["value"])
              for case in cases for item in case.findall("properties/property") if item.attrib["name"] in SINKS}
    if status == "passed" and (counts.keys() != set(SINKS) or any(counts.values())):
        status = "failed"
    return status, {"tests": tests, "counts": counts}


def access_control(_files, temp):
    status, tests, _ = test_result(temp, [
        "tests/security/test_denials.py", "tests/operations/test_ticket_clusters.py::test_restricted_ticket_excluded",
        "tests/security/test_access.py::test_protected_audit_feed_uses_existing_history_and_logs_read_denials",
    ])
    scenarios = {}
    for key, (pattern, denial, audit) in ACCESS.items():
        matches = [item for item in tests if pattern in item["name"]]
        passed = len(matches) == (2 if key == "NEG-06" else 1) and all(item["status"] == "passed" for item in matches)
        scenarios[key] = {"expected": denial, "actual": denial if passed else "unverified",
                          "audit_verified": audit if passed else None, "tests": matches}
    supplemental = [item for item in tests if item["name"].startswith(("test_restricted_ticket_excluded", "test_protected_audit"))]
    if status == "passed" and (len(supplemental) != 2 or any(not item["audit_verified"] for item in scenarios.values())):
        status = "failed"
    return status, {"scenarios": scenarios, "supplemental": supplemental}


def image_masking(_files, temp):
    status, tests, _ = test_result(temp, IMAGE_TESTS)
    return status, {"tests": tests}


CHECKS = {
    "static-analysis": (static_analysis, [BANDIT, "frontend rendering sink review"], ["backend/app", "frontend/src"]),
    "dependencies": (dependencies, [PIP_AUDIT, "npm audit"], ["backend/uv.lock", "frontend/package-lock.json"]),
    "secrets": (secrets_scan, [DETECTOR], ["project source, configuration, text fixtures"]),
    "leakage": (leakage, ["pytest", "SQLite", "HTTPX"], ["tests/security/test_sinks.py", "tests/security/test_guardrails.py"]),
    "access": (access_control, ["pytest", "FastAPI", "MCP", "SQLite"], ["tests/security/test_denials.py", "tests/operations/test_ticket_clusters.py",
                                                                      "tests/security/test_access.py"]),
    "image-masking": (image_masking, ["pytest", "Pillow"], list(IMAGE_TESTS)),
}


def main():
    from importlib.metadata import PackageNotFoundError, version

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    files = project_files()
    digest = hashlib.sha256()
    for path in files:
        digest.update(path.relative_to(ROOT).as_posix().encode() + b"\0")
        digest.update(hashlib.sha256(path.read_bytes()).digest())
    build = "sha256:" + digest.hexdigest()
    passed = True
    with TemporaryDirectory() as directory:
        for name, (check, tools, scope) in CHECKS.items():
            try:
                status, details = check(files, Path(directory))
            except (OSError, ValueError, KeyError, ET.ParseError, subprocess.TimeoutExpired):
                status, details = "blocked", {"reason": "Tool unavailable or missing, invalid or incomplete results"}
            tool_versions = []
            for tool in tools:
                if tool == "SQLite":
                    tool = f"SQLite=={sqlite3.sqlite_version}"
                elif tool not in {BANDIT, PIP_AUDIT, DETECTOR, "npm audit", "frontend rendering sink review"}:
                    try:
                        tool = f"{tool}=={version(tool)}"
                    except PackageNotFoundError:
                        tool = f"{tool} (version unavailable)"
                tool_versions.append(tool)
            report = dict(build_id=build, check=name, status=status, tools=tool_versions, inputs=scope, details=details)
            (args.output / f"{name}.json").write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
            print(f"{name}={status}", flush=True)
            passed &= status == "passed"
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
