"""Run explicitly against the local A-24 data. No downloads or model calls."""

import json
from collections import Counter
from datetime import datetime
from zoneinfo import ZoneInfo

from scripts.generate_data import DATA_DIR, digest

V2 = DATA_DIR / "generated/v2"
DEV = V2 / "development"
HELD = V2 / "holdout"


def rows(folder, name):
    with (folder / f"{name}.jsonl").open() as source:
        for line in source:
            yield json.loads(line)


def test_frozen_temporal_manifest():
    path = V2 / "manifest.json"
    assert digest(path) == "c753d25ccd99dea05ee192d95391da4a05c438720bb269e9a4bd571dd4412e7d"
    meta = json.loads(path.read_text())
    assert meta["dataset_version"] == "v2"
    actual = {str(p.relative_to(V2)): digest(p) for p in V2.rglob("*") if p.is_file() and p != path}
    assert actual == meta["hashes"]
    for name, expected in meta["sources"].items():
        assert digest(DATA_DIR / "raw" / name) == expected
    for sample in meta["sampling"].values():
        assert sample["candidates"] - sum(sample["rejected"].values()) - sample["unused_valid"] == 10_000


def test_months_and_identity_isolation():
    seen = {field: set() for field in ("trip_id", "rider_id", "driver_id", "provenance")}
    zone = ZoneInfo("America/New_York")
    for folder, months in [(DEV, ["2025-10", "2026-01", "2026-04", "2026-07"]), (HELD, ["2026-10"])]:
        counts = Counter()
        for row in rows(folder, "trips"):
            if row["currency"] == "INR":
                assert folder == DEV and row["provenance"] == "synthetic:Bengaluru:v1"
                continue
            month = datetime.fromisoformat(row["pickup_time"]).astimezone(zone).strftime("%Y-%m")
            assert row["provenance"].startswith(f"fhvhv_tripdata_{month}.parquet#row=")
            for field, values in seen.items():
                value = row[field]
                assert month in value and value not in values
                values.add(value)
            counts[month] += 1
        assert counts == dict.fromkeys(months, 10_000)


def test_no_future_records_in_development():
    dev_ids = {r["trip_id"] for r in rows(DEV, "trips")}
    held_ids = {r["trip_id"] for r in rows(HELD, "trips")}
    assert len(dev_ids) == 40_003 and len(held_ids) == 10_000
    assert dev_ids.isdisjoint(held_ids)
    for file in DEV.glob("*.jsonl"):
        for record in rows(DEV, file.stem):
            if "trip_id" in record:
                assert record["trip_id"] in dev_ids
            assert not {"gt_decision", "answerable", "cause", "issue"} & record.keys()
    disputes = {r["trip_id"] for r in rows(HELD, "disputes")}
    safety = {r["trip_id"] for r in rows(HELD, "safety")}
    assert len(disputes) == 50 and len(safety) == 100
    assert disputes.isdisjoint(safety) and (disputes | safety) <= held_ids
