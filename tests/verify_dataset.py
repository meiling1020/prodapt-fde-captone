"""Explicit local acceptance check for the frozen v1 dataset, outside CI discovery."""

import json
from collections import Counter, defaultdict
from pathlib import Path

from scripts.generate_data import digest

BASE = Path(__file__).resolve().parents[1] / "data/generated/v1"
DEV, HELD, LABELS = (BASE / s for s in ("development", "holdout", "evaluation"))


def rows(folder, name):
    with (folder / f"{name}.jsonl").open() as source:
        for line in source:
            yield json.loads(line)


def test_frozen_files_and_record_budget():
    manifest = BASE / "manifest.json"
    assert digest(manifest) == "476fb266048cf83a9e669b140a983cb5039e9c7906498dbc7b37a4b254ec639f"
    meta = json.loads(manifest.read_text())
    actual = {str(p.relative_to(BASE)): digest(p) for p in BASE.rglob("*")
              if p.is_file() and p != manifest}
    assert actual == meta["hashes"]
    counts = Counter()
    for folder in (DEV, HELD):
        for file in folder.glob("*.jsonl"):
            for record in rows(folder, file.stem):
                # Support records carry an empty severity field from CaseRecord.
                unexpected = {"gt_decision", "cause", "issue", "answerable"} & record.keys()
                has_severity = record.get("severity") is not None
                assert not unexpected and not has_severity
                counts[file.stem] += 1
    assert counts == meta["counts"]
    assert counts.total() == meta["total"] == 99559
    assert counts["zones"] == 265 and counts["documents"] == 200 and counts["policies"] == 20
    assert counts["trips"] == 40003 and counts["tickets"] == 20000 and counts["safety"] == 300
    for folder in (DEV, HELD):
        assert all((folder / r["file"]).is_file() for r in rows(folder, "documents"))
    assert all((DEV / r["file"]).read_bytes().startswith(b"%PDF") for r in rows(DEV, "policies"))


def test_linked_splits_and_incident_counts():
    training, evaluation = [{r["trip_id"] for r in rows(f, "trips")} for f in (DEV, HELD)]
    assert not training & evaluation and len(training | evaluation) == 40003
    for folder, ids in ((DEV, training), (HELD, evaluation)):
        for name in ("safety", "disputes"):
            assert all(r["trip_id"] in ids for r in rows(folder, name))
    tickets = list(rows(DEV, "tickets"))
    assert all(r["trip_id"] in training for r in tickets)
    assert Counter(r["zone"] for r in tickets if r["city"] == "Bengaluru") == {"A": 1400, "B": 1000}
    assert sorted(Counter(a["service"] for a in rows(DEV, "alerts")).values()) == [120]*5
    assert len(list(rows(LABELS, "incidents"))) == 5
    assert Counter(r["severity"] for r in rows(LABELS, "safety")) == dict.fromkeys(["S1","S2","S3","S4"], 25)
    assert Counter(r["answerable"] for r in rows(LABELS, "questions")) == {True: 50, False: 20}
    for name in ("disputes", "documents"):
        assert len(list(rows(LABELS, name))) == 50


def test_schedules_and_endpoints():
    plans = list(rows(DEV, "traces"))
    assert Counter(r["interval_seconds"] for r in plans) == {4: 4, 42: 1996}
    series = defaultdict(set)
    for point in rows(DEV, "points"):
        series[point["trip_id"]].add(point["sequence"])
    gaps = 0
    for plan in plans:
        indices = series[plan["trip_id"]]
        assert min(indices) == 0 and max(indices) == plan["expected"]-1
        gaps += plan["expected"] - len(indices)
    assert gaps == 20


def test_development_privacy_boundary():
    """Use only the frozen development inputs. No holdout labels are needed."""
    from io import BytesIO
    from PIL import Image
    from app.security.images import protected_png
    from app.security.privacy import protected_payload

    meta = json.loads((BASE / "manifest.json").read_text())
    reviewed = {value: "licence-v1" for name, value in meta["hashes"].items()
                if name.startswith("development/") and name.endswith(".png")}
    checked = 0
    for document in rows(DEV, "documents"):
        source = (DEV / document["file"]).read_bytes()
        masked = protected_png(source, reviewed=reviewed)
        with Image.open(BytesIO(masked)) as result:
            assert not result.info and result.crop((0, 80, 800, 320)).getbbox() is None
        checked += 1
    assert checked == 100

    # Exercise both text and nested metadata. Only report the number of leaks.
    probe = next(rows(DEV, "privacy"))
    markers = [probe["phone"], probe["saved_place"], *map(str, probe["latlon"])]
    for sink in ("model_input", "model_output", "embedding", "vector", "telemetry"):
        payload = protected_payload("fare " + json.dumps(probe),
                                    {"access_label": "support", "details": probe}, destination=sink)
        leaks = sum(marker in json.dumps(payload) for marker in markers)
        assert leaks == 0
