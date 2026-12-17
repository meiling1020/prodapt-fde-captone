"""Demonstrate a blocked and corrected smoke run in a disposable copy."""

import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from smoke import ROOT, build_inputs


def run(work: Path, label: str, expected: int) -> str:
    result = subprocess.run(
        [sys.executable, "ci/smoke.py"], cwd=work, capture_output=True, text=True
    )
    if result.returncode != expected or "fixture-output-marker" in result.stdout + result.stderr:
        raise SystemExit(f"{label}: unexpected exit or unfiltered output")
    lines = result.stdout.splitlines()
    expected_summary = "smoke=failed pytest_exit=1" if expected else "smoke=passed"
    failures = lines[1:-1]
    if any(line.startswith("failed_test=") for line in failures) != bool(expected) or any(
        not re.fullmatch(r"failed_test=test_\w+|test_location=\w+_[0-9]+|error_type=[A-Za-z0-9_]+", line) for line in failures
    ):
        raise SystemExit(f"{label}: unexpected test diagnostics")
    if len(lines) < 2 or lines[-1] != expected_summary or result.stderr:
        raise SystemExit(f"{label}: unexpected smoke summary")
    print(f"{label} exit={result.returncode}")
    print(result.stdout, end="")
    return lines[0]


def main() -> None:
    with tempfile.TemporaryDirectory() as folder:
        work = Path(folder)
        for source in build_inputs():
            target = work / source.relative_to(ROOT)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, target)

        # Change only the copied health result. Keep the actual smoke assertions.
        entry = work / "backend/app/main.py"
        original = entry.read_bytes()
        broken = original.replace(b'"ok"', b'"fixture-output-marker"', 1)
        if original == broken:
            raise SystemExit("Health fixture changed. Review the failure demonstration.")
        entry.write_bytes(broken)
        failed = run(work, "intentional_failure", 1)
        entry.write_bytes(original)
        passed = run(work, "corrected", 0)
        if failed == passed:
            raise SystemExit("Build identity did not reflect the changed input")


if __name__ == "__main__":
    main()
