"""Run the capstone tests offline and emit only a safe build summary."""

import hashlib
import re
import subprocess
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def build_inputs():
    """Hash and copy the same project files in both smoke runs."""
    yield ROOT / "backend/pyproject.toml"
    yield ROOT / "backend/uv.lock"
    yield Path(__file__).resolve()
    yield ROOT / "ci/release.py"
    yield from sorted((ROOT / "tests/fixtures/quality").glob("*.jsonl"))
    # Include the bundled smoke fixtures without any downloaded or generated datasets.
    sample_dir = ROOT / "data/samples"
    yield from sorted(sample_dir.rglob("*.json"))
    yield from sorted((sample_dir / "licences").glob("*.jpg"))
    yield sample_dir / "licences/README.txt"
    yield from sorted(sample_dir.rglob("*.pdf"))
    yield sample_dir / "trips.csv"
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
    result = subprocess.run(
        [sys.executable, "-m", "pytest", "-c", "backend/pyproject.toml",
         "tests", "-q", "-W", "error", "--tb=short", "-rfE", "--color=no"],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
    )
    if result.returncode:
        # Only report test functions declared in the suite. Drop parameters and paths.
        names = set(re.findall(
            rb"^(?:FAILED|ERROR) [^\n\[]+?::(test_\w+)(?=\[| |$)",
            result.stdout, re.MULTILINE,
        ))
        if names:
            declared = {
                name for path in (ROOT / "tests").rglob("test_*.py")
                for name in re.findall(rb"def (test_\w+)\(", path.read_bytes())
            }
            for name in sorted(names & declared):
                print(f"failed_test={name.decode('ascii')}")
        # Restrict locations to known test files and errors to fixed categories.
        for path in (ROOT / "tests").rglob("*.py"):
            location = re.escape(path.relative_to(ROOT).as_posix().encode())
            for line in sorted(set(re.findall(rb"^" + location + rb":([0-9]{1,6}):", result.stdout, re.M))):
                print(f"test_location={path.stem}_{int(line)}")
        for kind in ("AssertionError", "ResourceWarning", "PytestUnraisableExceptionWarning",
                     "MemoryObjectReceiveStream", "MemoryObjectSendStream", "sqlite3.Connection",
                     "socket.socket", "event loop", "TextIOWrapper", "BufferedReader",
                     "OperationalError", "TimeoutError", "ValidationError", "KeyError", "ValueError"):
            if kind.encode() in result.stdout:
                label = kind.replace(".", "_").replace(" ", "_")
                print(f"error_type={label}")
        print(f"smoke=failed pytest_exit={result.returncode}")
        return result.returncode

    print("smoke=passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
