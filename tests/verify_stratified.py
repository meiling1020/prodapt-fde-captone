"""Check the local v3 exports independently of the generator's numeric codes."""

import json
from collections import Counter
from datetime import datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

from scripts.generate_data import DATA_DIR, digest

ROOT = DATA_DIR / "generated"
V3 = ROOT / "v3"
DEV, HELD = V3 / "development", V3 / "holdout"
NY = ZoneInfo("America/New_York")


def rows(folder, name):
    with (folder / f"{name}.jsonl").open() as stream:
        for line in stream:
            yield json.loads(line)


def test_stratified_freeze():
    path = V3 / "manifest.json"
    assert digest(path) == "0c8354604aa20c436742160ac63fa5ab24c93109e43ef9b01879d9a948b0775e"
    meta = json.loads(path.read_text())
    assert meta["dataset_version"] == "v3"
    assert meta["sources"] == json.loads((ROOT / "v2/manifest.json").read_text())["sources"]
    actual = {str(p.relative_to(V3)): digest(p) for p in V3.rglob("*") if p.is_file() and p != path}
    assert actual == meta["hashes"]


def test_exported_monthly_quotas():
    stats = json.loads((V3 / "manifest.json").read_text())["sampling"]
    for folder, months in [(DEV, ["2025-10", "2026-01", "2026-04", "2026-07"]), (HELD, ["2026-10"])]:
        cells = {month: Counter() for month in months}
        for row in rows(folder, "trips"):
            if row["currency"] == "INR":
                assert folder == DEV and row["provenance"] == "synthetic:Bengaluru:v1"
                continue
            pickup = datetime.fromisoformat(row["pickup_time"]).astimezone(NY)
            month = pickup.strftime("%Y-%m")
            assert month in months and month in row["provenance"]
            miles, fare = row["trip_miles"], Decimal(row["final_fare"])
            # Reconstruct each category using human-readable comparisons.
            key = "/".join([
                "high" if int(row["pickup_zone"]) in stats[month]["high_demand_zones"] else "lower",
                "peak" if 7 <= pickup.hour < 10 or 16 <= pickup.hour < 19 else "off_peak",
                "weekend" if pickup.weekday() >= 5 else "weekday",
                "short" if miles < 2 else "medium" if miles < 8 else "long",
                "low" if fare < 15 else "mid" if fare < 35 else "high",
            ])
            cells[month][key] += 1
        for month, actual in cells.items():
            sample = stats[month]
            assert sample["eligible"] + sample["excluded"] == sample["source_rows"]
            assert sum(c["population"] for c in sample["cells"].values()) == sample["eligible"]
            assert len(actual) == 72 and actual.total() == 10_000
            assert dict(actual) == {key: c["selected"] for key, c in sample["cells"].items()}
            for key, count in actual.items():
                expected = sample["cells"][key]["population"] * 10_000 / sample["eligible"]
                assert abs(count - expected) < 1


def test_stratified_isolation_and_links():
    training = list(rows(DEV, "trips"))
    testing = list(rows(HELD, "trips"))
    assert len(training) == 40_003 and len(testing) == 10_000
    for field in ("trip_id", "driver_id", "rider_id"):
        assert len({r[field] for r in training + testing}) == 50_003
    old_test = {r["provenance"] for v in ("v1", "v2") for r in rows(ROOT / v / "holdout", "trips")}
    assert old_test.isdisjoint(r["provenance"] for r in training)
    for folder, trips in [(DEV, training), (HELD, testing)]:
        ids = {r["trip_id"] for r in trips}
        for path in folder.glob("*.jsonl"):
            for record in rows(folder, path.stem):
                if "trip_id" in record:
                    assert record["trip_id"] in ids
                assert not {"gt_decision", "issue", "cause", "answerable"} & record.keys()
