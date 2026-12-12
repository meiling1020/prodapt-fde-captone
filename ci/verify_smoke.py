"""Demonstrate a blocked and corrected smoke run in a disposable copy."""

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def run(work: Path, label: str, expected: int) -> str:
    result = subprocess.run(
        [sys.executable, "ci/smoke.py"], cwd=work, capture_output=True, text=True
    )
    if result.returncode != expected or "fixture-output-marker" in result.stdout + result.stderr:
        raise SystemExit(f"{label}: unexpected exit or unfiltered output")
    lines = result.stdout.splitlines()
    expected_summary = "smoke=failed pytest_exit=1" if expected else "smoke=passed"
    if len(lines) != 2 or lines[1] != expected_summary or result.stderr:
        raise SystemExit(f"{label}: unexpected smoke summary")
    print(f"{label} exit={result.returncode}")
    print(result.stdout, end="")
    return lines[0]


def main() -> None:
    with tempfile.TemporaryDirectory() as folder:
        work = Path(folder)
        files = ["ci/smoke.py", "backend/pyproject.toml", "backend/uv.lock"]
        files.append("scripts/generate_data.py")
        files.append("scripts/enrich_data.py")
        files.append("scripts/ingest_data.py")
        for directory in ("backend/app", "tests"):
            files.extend(p.relative_to(ROOT) for p in (ROOT / directory).rglob("*.py"))
        for name in files:
            (work / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / name, work / name)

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
