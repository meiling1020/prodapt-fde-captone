"""Run the capstone tests offline and emit only a safe build summary."""

import hashlib
import re
import subprocess
import sys
import tempfile
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def pytest_addoption(parser):
    parser.addoption("--smoke-summary", type=Path)


def pytest_terminal_summary(terminalreporter, config):
    """Export source test names and phases without assertion or fixture output."""
    summary = config.getoption("--smoke-summary")
    if summary is None:
        return
    failures = terminalreporter.stats.get("failed", []) + terminalreporter.stats.get("error", [])
    lines = set()
    for report in failures:
        name = report.nodeid.split("[", 1)[0]
        if not re.fullmatch(r"tests/(?:\w+/)*test_\w+\.py(?:::[A-Za-z_]\w*)*", name):
            name = "unknown"
        phase = report.when if report.when in {"setup", "call", "teardown"} else "collection"
        lines.add(f"failed_test={name} phase={phase}")
    summary.write_text("".join(line + "\n" for line in sorted(lines)), encoding="utf-8")


def build_inputs():
    """Hash and copy the same project files in both smoke runs."""
    yield ROOT / "backend/pyproject.toml"
    yield ROOT / "backend/uv.lock"
    yield Path(__file__).resolve()
    # Include the bundled smoke fixtures without any downloaded or generated datasets.
    sample_dir = ROOT / "data/samples"
    yield from sorted(sample_dir.rglob("*.json"))
    yield from sorted((sample_dir / "licences").glob("*.jpg"))
    yield sample_dir / "licences/README.txt"
    yield sample_dir / "licences/synthetic-driver-licence.pdf"
    yield sample_dir / "trips.csv"
    yield from sorted((sample_dir / "policy-rag").rglob("*.pdf"))
    yield from sorted((ROOT / "tests/fixtures/quality").glob("*.jsonl"))
    for directory in ("scripts", "backend/app", "tests"):
        yield from sorted((ROOT / directory).rglob("*.py"))


def main() -> int:
    manifest = ROOT / "backend/pyproject.toml"
    version = tomllib.loads(manifest.read_text())["project"]["version"]
    digest = hashlib.sha256()
    for path in build_inputs():
        digest.update(path.relative_to(ROOT).as_posix().encode() + b"\0")
        digest.update(hashlib.sha256(path.read_bytes()).digest())

    print(f"build={version} inputs_sha256={digest.hexdigest()}", flush=True)
    if not (ROOT / "tests/test_smoke.py").is_file():
        print("smoke=failed reason=missing_smoke_suite")
        return 1

    # Keep assertion values, captured output and local paths out of CI logs.
    with tempfile.TemporaryDirectory() as folder:
        summary = Path(folder) / "failures.txt"
        result = subprocess.run(
            [sys.executable, "-m", "pytest", "-c", "backend/pyproject.toml", "--rootdir", ".",
             "tests", "-q", "-W", "error", "-p", "ci.smoke", "--smoke-summary", str(summary)],
            cwd=ROOT,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        if result.returncode and summary.is_file():
            print(summary.read_text(encoding="utf-8"), end="")
    if result.returncode:
        print(f"smoke=failed pytest_exit={result.returncode}")
        return result.returncode

    print("smoke=passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
