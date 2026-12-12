"""Run the capstone tests offline and emit only a safe build summary."""

import hashlib
import subprocess
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    manifest = ROOT / "backend/pyproject.toml"
    version = tomllib.loads(manifest.read_text())["project"]["version"]
    inputs = [manifest, ROOT / "backend/uv.lock", Path(__file__).resolve()]
    inputs.append(ROOT / "scripts/generate_data.py")
    inputs.append(ROOT / "scripts/enrich_data.py")
    inputs.append(ROOT / "scripts/ingest_data.py")
    for directory in ("backend/app", "tests"):
        inputs.extend(sorted((ROOT / directory).rglob("*.py")))

    digest = hashlib.sha256()
    for path in inputs:
        digest.update(path.relative_to(ROOT).as_posix().encode() + b"\0")
        digest.update(hashlib.sha256(path.read_bytes()).digest())

    print(f"build={version} inputs_sha256={digest.hexdigest()}", flush=True)
    if not (ROOT / "tests/test_smoke.py").is_file():
        print("smoke=failed reason=missing_smoke_suite")
        return 1

    # Keep assertion values, captured output and local paths out of CI logs.
    result = subprocess.run(
        [sys.executable, "-m", "pytest", "-c", "backend/pyproject.toml",
         "tests", "-q", "-W", "error"],
        cwd=ROOT,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    if result.returncode:
        print(f"smoke=failed pytest_exit={result.returncode}")
        return result.returncode

    print("smoke=passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
