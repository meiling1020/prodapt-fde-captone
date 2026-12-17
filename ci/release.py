"""Run the three release gates against one local source bundle."""
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from uuid import uuid4
import xml.etree.ElementTree as ET
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parents[1]
GATES = ("functional", "security", "quality")
SECURITY = {"static-analysis", "dependencies", "secrets", "leakage", "access", "image-masking"}
SUITES = (
    "tests/tickets/test_fares.py",
    "tests/tickets/test_dispute.py",
    "tests/tickets/test_triage.py",
    "tests/tickets/test_intake.py",
    "tests/reviews/test_actions.py",
)


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def bundle(path):
    from security import project_files

    files = set(project_files())
    files.update((ROOT / "data/samples").rglob("*.pdf"))
    files.update((ROOT / "tests/fixtures/quality").glob("*.jsonl"))
    with ZipFile(path, "x") as archive:
        for source in sorted(files):
            name = source.relative_to(ROOT).as_posix()
            if source.resolve() != source:
                raise ValueError("Unexpected source link")
            archive.writestr(ZipInfo(name), source.read_bytes(), compress_type=ZIP_DEFLATED)
    return digest(path)


def execute(work, *args):
    result = subprocess.run([sys.executable, *map(str, args)], cwd=work, timeout=600,
                            env={**os.environ, "PYTHONPATH": str(work / "backend")},
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return result.returncode


def functional(work, run):
    with TemporaryDirectory() as folder:
        xml = Path(folder) / "results.xml"
        code = execute(work, "-m", "pytest", "-c", "backend/pyproject.toml", "-W", "error",
                       "--rootdir=.", "--junitxml", xml, *SUITES)
        cases = ET.parse(xml).findall(".//testcase")
        suites = {case.get("classname", "").split(".")[-1] for case in cases}
        clean = not code and all(case.find(tag) is None for case in cases for tag in ("skipped", "error", "failure"))
        return {"status": "passed" if clean and suites == {Path(path).stem for path in SUITES} else "failed", "tests": len(cases)}


def security_checks(work, run):
    directory = run / "security"
    code = execute(work, "ci/security.py", "--output", directory)
    reports = [json.loads(path.read_text()) for path in directory.glob("*.json")]
    checks = {r["check"]: r["status"] for r in reports}
    complete = (len(reports) == len(SECURITY) and checks.keys() == SECURITY
                and len({r["build_id"] for r in reports}) == 1)
    passed = complete and not code and set(checks.values()) == {"passed"}
    return {"status": "passed" if passed else "failed", "checks": checks}


def quality(work, run):
    output = run / "quality.json"
    code = execute(work, "-m", "scripts.evaluation.evaluate_quality", "holdout", "--verified-safety-trips",
                   "--dataset", ROOT / "data/generated/ride-hailing-operations",
                   "--local-ocr", "--evidence-dir", ROOT / ".runtime/quality-evidence", "--output", output)
    report = json.loads(output.read_text())
    checks = report["checks"]
    required = {"disputes", "archived_s1", "safety_golden", "ocr", "extractive", "openai", "local_slm"}
    passed = (not code and checks.keys() == required and set(checks.values()) == {"passed"}
              and report["release_gate"] == "passed")
    return {"status": "passed" if passed else "failed", "checks": checks}


def checked(check, work, run):
    try:
        return check(work, run)
    except (OSError, ValueError, KeyError, TypeError, ET.ParseError, subprocess.TimeoutExpired):
        return {"status": "blocked", "reason": "missing or invalid gate output"}


def smoke(archive):
    with TemporaryDirectory() as folder:
        with ZipFile(archive) as package:
            package.extractall(folder)
        return execute(Path(folder), "-m", "pytest", "-c", "backend/pyproject.toml",
                       "tests/test_smoke.py", "-W", "error") == 0


def promote(stage, archive, record):
    manifest = stage / "manifest.json"
    previous = manifest.read_bytes() if manifest.exists() else None
    record.update(previous=json.loads(previous) if previous else None, promoted=False)
    results = record["gates"]
    blocked = [gate for gate in GATES if results.get(gate, {}).get("status") != "passed"]
    if blocked:
        record["blocked_by"] = blocked
    else:
        stage.mkdir(parents=True, exist_ok=True)
        candidate = stage / (record["run_id"] + ".zip")
        shutil.copyfile(archive, candidate)
        if digest(candidate) != record["sha256"] or not smoke(candidate) or digest(candidate) != record["sha256"]:
            record["blocked_by"] = ["checksum_or_smoke"]
        else:
            entry = {key: record[key] for key in ("run_id", "sha256")}
            pending = candidate.with_suffix(".json")
            pending.write_text(json.dumps(entry, sort_keys=True))
            pending.replace(manifest)
            record["promoted"] = True
    record["after"] = json.loads(manifest.read_bytes()) if manifest.exists() else None


def main():
    home = ROOT / ".runtime/release"
    run = home / "runs" / uuid4().hex
    run.mkdir(parents=True)
    archive = run / "source.zip"
    record = dict(run_id=run.name, target="simulated-local", sha256=bundle(archive))
    with TemporaryDirectory() as folder:
        work = Path(folder).resolve()
        with ZipFile(archive) as package:
            package.extractall(work)
        (work / ".runtime").mkdir()
        for name in ("uv-cache", "liteparse-models"):
            (work / ".runtime" / name).symlink_to(ROOT / ".runtime" / name, target_is_directory=True)
        with ThreadPoolExecutor(max_workers=3) as pool:
            jobs = [pool.submit(checked, check, work, run) for check in (functional, security_checks, quality)]
            record["gates"] = {name: job.result() for name, job in zip(GATES, jobs, strict=True)}
    promote(home / "staging", archive, record)
    (run / "result.json").write_text(json.dumps(record, sort_keys=True, indent=2) + "\n")
    print(json.dumps(record))
    return int(not record["promoted"])


if __name__ == "__main__":
    sys.exit(main())
