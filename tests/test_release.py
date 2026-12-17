"""Synthetic controller tests. No external services or actual promotion."""
import pytest

from ci import release


@pytest.mark.parametrize("gate", release.GATES)
def test_block_then_correct(tmp_path, gate):
    stage = tmp_path / "simulated"
    stage.mkdir()
    manifest = stage / "manifest.json"
    before = b'{"run_id":"old","sha256":"old"}'
    manifest.write_bytes(before)
    source = tmp_path / "source.zip"
    with release.ZipFile(source, "w") as archive:
        for path in ("backend/pyproject.toml", "tests/test_smoke.py"):
            archive.write(release.ROOT / path, path)
        for path in (release.ROOT / "data/samples").rglob("*"):
            if path.is_file():
                archive.write(path, path.relative_to(release.ROOT))
        for path in (release.ROOT / "backend/app").rglob("*.py"):
            archive.write(path, path.relative_to(release.ROOT))
    results = {key: {"status": "passed"} for key in release.GATES}
    run = dict(run_id="blocked", sha256=release.digest(source), gates=results)
    results[gate]["status"] = "failed"
    release.promote(stage, source, run)
    assert run["blocked_by"] == [gate] and manifest.read_bytes() == before
    results[gate]["status"] = "passed"
    fixed = dict(run_id="fixed", sha256=run["sha256"], gates=results)
    release.promote(stage, source, fixed)
    assert fixed["promoted"] and fixed["after"]["sha256"] == release.digest(stage / "fixed.zip")


def test_missing_result_and_bad_build_leave_staging_empty(tmp_path, monkeypatch):
    record = dict(run_id="missing", gates={}, sha256="incorrect")
    source = tmp_path / "source.zip"
    source.write_bytes(b"invalid")
    release.promote(tmp_path, source, record)
    assert record["blocked_by"] == list(release.GATES)
    record["gates"] = {key: {"status": "passed"} for key in release.GATES}
    release.promote(tmp_path, source, record)
    assert not record["promoted"]
    record.update(run_id="smoke", sha256=release.digest(source))
    monkeypatch.setattr(release, "smoke", lambda path: False)
    release.promote(tmp_path, source, record)
    assert not record["promoted"] and not (tmp_path / "manifest.json").exists()
