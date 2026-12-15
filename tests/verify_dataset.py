"""Explicit local checks for frozen datasets. Regular CI uses small test_data fixtures."""

import json
from collections import Counter, defaultdict
from datetime import datetime
from decimal import Decimal
from hashlib import sha256
from zoneinfo import ZoneInfo

import pytest

from scripts.ingest_data import PARENT, PIN, NYC_EXPORT, SUPPORT_EXPORT, TRIP_RAW, dataset_rows, digest, hashes

NY = ZoneInfo("America/New_York")
MONTHS = {"development": ("2025-10", "2026-01", "2026-04", "2026-07"), "holdout": ("2026-10",)}
# The sorted trip IDs from the verified v3 dispute holdout. Retain the check without retaining v3.
V3_DISPUTE_HOLDOUT_SHA256 = "ab61205f1248a6facc8067d6376a611b46c2597e7e9cf61358b63ff2facd560c"


def rows(folder, name):
    with (folder / f"{name}.jsonl").open(encoding="utf-8") as stream:
        for line in stream:
            yield json.loads(line)


def manifest():
    path = NYC_EXPORT / "manifest.json"
    assert digest(path) == PIN
    return json.loads(path.read_text())


def source_rows(folder, name):
    return dataset_rows(NYC_EXPORT, manifest(), folder.name, name)


def test_frozen_files_and_record_budget():
    base = NYC_EXPORT
    meta = manifest()
    actual = {str(p.relative_to(base)): digest(p) for p in base.rglob("*")
              if p.is_file() and p != base / "manifest.json"}
    assert not (meta["hashes"].keys() & meta["tlc_hashes"].keys())
    assert actual == meta["hashes"] | meta["tlc_hashes"]
    assert hashes(SUPPORT_EXPORT) == meta["support_hashes"]
    assert meta["dataset_version"] == "v4"

    dev, held = base / "development", base / "holdout"
    counts = Counter()
    for folder in (dev, held):
        sources = {file.stem for file in folder.glob("*.jsonl")} - {"ticket_links", "bengaluru_trips"}
        sources.add("trips")
        if folder == dev:
            sources.update(("tickets", "zones"))
        for source in sources:
            for record in source_rows(folder, source):
                # Support records carry an empty severity field from TicketRecord.
                unexpected = {"gt_decision", "cause", "issue", "answerable"} & record.keys()
                unexpected |= {"scenario", "justified", "anomaly", "gt_amount"} & record.keys()
                has_severity = record.get("severity") is not None
                assert not unexpected and not has_severity
                counts[source] += 1
    assert counts == meta["counts"]
    assert counts.total() == meta["total"] == 112701
    assert counts["zones"] == 265 and counts["policies"] == 20
    assert counts["trips"] == 50003 and counts["tickets"] == 20000 and counts["safety"] == 300
    assert not list(base.rglob("documents.jsonl"))
    assert not list(base.rglob("D-*.png"))
    assert not list(dev.glob("*.pdf"))
    assert all(r["clauses"] for r in rows(dev, "policies"))


def test_linked_splits_and_incident_counts():
    base = NYC_EXPORT
    dev, held, labels = base / "development", base / "holdout", base / "evaluation"
    training, evaluation = [{r["trip_id"] for r in source_rows(f, "trips")} for f in (dev, held)]
    assert training.isdisjoint(evaluation)
    assert (len(training), len(evaluation)) == (40_003, 10_000)
    for folder, ids in ((dev, training), (held, evaluation)):
        for file in folder.glob("*.jsonl"):
            for record in rows(folder, file.stem):
                if "trip_id" in record:
                    assert record["trip_id"] in ids
    disputes = {r["trip_id"] for r in rows(held, "disputes")}
    safety = {r["trip_id"] for r in rows(held, "safety")}
    assert len(disputes) == 50 and len(safety) == 100 and disputes.isdisjoint(safety)
    tickets = list(source_rows(dev, "tickets"))
    assert all(r["trip_id"] in training for r in tickets)
    assert Counter(r["zone"] for r in tickets if r["city"] == "Bengaluru") == {"A": 1400, "B": 1000}
    assert sorted(Counter(a["service"] for a in rows(dev, "alerts")).values()) == [120]*5
    assert len(list(rows(labels, "incidents"))) == 5
    assert Counter(r["severity"] for r in rows(labels, "safety")) == dict.fromkeys(["S1","S2","S3","S4"], 25)
    assert Counter(r["answerable"] for r in rows(labels, "questions")) == {True: 50, False: 20}
    assert len(list(rows(labels, "disputes"))) == 50


def test_months_and_identity_isolation():
    seen = {field: set() for field in ("trip_id", "rider_id", "driver_id", "provenance")}
    for split, months in MONTHS.items():
        folder = NYC_EXPORT / split
        counts = Counter()
        for row in source_rows(folder, "trips"):
            if row["currency"] == "INR":
                assert split == "development" and row["provenance"] == "synthetic:Bengaluru:v1"
                continue
            month = datetime.fromisoformat(row["pickup_time"]).astimezone(NY).strftime("%Y-%m")
            assert row["provenance"].startswith(f"fhvhv_tripdata_{month}.parquet#row=")
            for field, values in seen.items():
                value = row[field]
                assert month in value and value not in values
                values.add(value)
            counts[month] += 1
        assert counts == dict.fromkeys(months, 10_000)


def test_v4_inherited_monthly_quotas():
    stats = manifest()["sampling"]
    for split, months in MONTHS.items():
        folder = NYC_EXPORT / split
        cells = {month: Counter() for month in months}
        for row in source_rows(folder, "trips"):
            if row["currency"] == "INR":
                assert split == "development" and row["provenance"] == "synthetic:Bengaluru:v1"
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


def test_v4_lineage():
    assert manifest()["parent_sha256"] == PARENT


def test_v4_canonical_tlc_files():
    assert set(manifest()["tlc_hashes"]) == {"development/trips.jsonl", "holdout/trips.jsonl", "zones.jsonl"}
    assert set(hashes(SUPPORT_EXPORT)) == {"tickets.jsonl"}
    assert all(set(row) == {"ticket_id", "channel", "text", "bitext_row"} for row in rows(SUPPORT_EXPORT, "tickets"))
    for split, count in (("development", 40_000), ("holdout", 10_000)):
        trips = [row for row in source_rows(NYC_EXPORT / split, "trips") if row["currency"] == "USD"]
        for raw, derived in zip(trips, rows(NYC_EXPORT / split, "trips"), strict=True):
            assert set(derived) == {"trip_id", "request_time", "pickup_time", "dropoff_time", "pickup_zone",
                                    "dropoff_zone", "trip_miles", "trip_time", "provenance", "base_passenger_fare_usd"}
            assert derived.pop("base_passenger_fare_usd") == raw["final_fare"]
            assert all(raw[field] == value for field, value in derived.items())
        assert len(trips) == count


def test_v4_rebuild_from_raw(tmp_path):
    from scripts.ingest_data import DatasetError, sources
    from scripts.ingest_data import prepare_exports

    try:
        sources(TRIP_RAW)
    except DatasetError:
        pytest.skip("Raw NYC TLC and Bitext inputs are required for a full rebuild")

    scenario_root = tmp_path / "scenarios"
    rebuilt = scenario_root / "generated"
    support = tmp_path / "support"
    expected = manifest()
    assert prepare_exports(rebuilt, support) == expected
    assert digest(rebuilt / "manifest.json") == PIN
    assert set(scenario_root.iterdir()) == {rebuilt}
    assert hashes(rebuilt) == hashes(NYC_EXPORT)
    assert hashes(support) == hashes(SUPPORT_EXPORT)


def reconstruct(trip, plan, samples, fare, events):
    """Read only runtime evidence. Measure each leg independently of the simulation."""
    from pyproj import Geod

    earth = Geod(ellps="WGS84")
    samples.sort(key=lambda p: p["occurred_at"])
    times = [datetime.fromisoformat(p["occurred_at"]) for p in samples]
    assert times[0] == datetime.fromisoformat(trip["pickup_time"])
    assert times[-1] == datetime.fromisoformat(trip["dropoff_time"])
    duration = (times[-1]-times[0]).total_seconds()
    step = plan["interval_seconds"]
    assert plan["expected"] == 1 + (duration+step-1)//step
    assert all((t-times[0]).total_seconds() == min(duration, p["sequence"]*step)
               for t, p in zip(times, samples))
    gaps = [(b-a).total_seconds() for a, b in zip(times, times[1:])]
    assert min(gaps) > 0
    legs = [earth.inv(a["lon"], a["lat"], b["lon"], b["lat"])[2]
            for a, b in zip(samples, samples[1:])]
    jump = any(m/s > 100 for m, s in zip(legs, gaps))
    missing = len(samples) < .8*plan["expected"] or max(gaps) > 60
    delay = duration-plan["planned_seconds"] > max(300, .3*plan["planned_seconds"])
    settled = [e for e in events if e["status"] == "settled"]
    assert all(e["currency"] == fare["currency"] == trip["currency"] == "USD" for e in events)
    assert len({e["event_id"] for e in events}) == len(events)
    assert len({e["obligation"] for e in events}) == 1
    assert all(datetime.fromisoformat(e["occurred_at"]) >= times[-1] for e in events)
    fixed, rate = fare["fixed_cents"], fare["cents_per_100m"]
    assert fixed >= 0 and rate > 0
    assert fixed + rate*fare["billed_units"] == Decimal(trip["final_fare"])*100
    if jump or missing or delay or not settled:
        return "needs_review", None
    payment, = settled
    paid = int(Decimal(payment["amount"])*100)
    assert paid == fixed+rate*fare["billed_units"]
    actual = round(sum(legs))
    assert (actual+50)//100 == fare["billed_units"]
    expected = plan.get("verified_change", {}).get("distance_metres", plan["planned_metres"])
    allowed = expected if actual-expected > max(1000, .2*expected) else actual
    credits = sum(int(Decimal(e["amount"])*100) for e in events if e["status"] == "correction")
    due = fixed + rate*((allowed+50)//100)
    cents = min(payment["refundable_cents"], max(0, paid-due-credits))
    return ("refund", f"{cents/100:.2f}") if cents else ("no_refund", None)


@pytest.mark.parametrize("split", MONTHS)
def test_v4_evidence(split):
    from app.contracts import TicketRecord

    base = NYC_EXPORT
    folder = base / split
    cases = [TicketRecord.model_validate(r) for r in rows(folder, "disputes")]
    ids = {c.trip_id for c in cases}
    assert len(ids) == len(cases) == (10 if split == "development" else 50)
    assert ids.isdisjoint(s["trip_id"] for s in rows(folder, "safety"))
    if split == "holdout":
        assert sha256("\n".join(sorted(ids)).encode()).hexdigest() == V3_DISPUTE_HOLDOUT_SHA256
    linked = {}
    for name in ("trips", "traces", "points", "payments", "fares"):
        linked[name] = defaultdict(list)
        for r in source_rows(folder, name):
            if r["trip_id"] in ids:
                linked[name][r["trip_id"]].append(r)
        assert set(linked[name]) == ids
    policies = list(rows(base / "development", "policies"))
    predictions = {}
    for case in cases:
        ref = case.trip_id
        trip, = linked["trips"][ref]
        plan, = linked["traces"][ref]
        fare, = linked["fares"][ref]
        assert case.evidence_version == trip["evidence_version"]
        assert case.access_label == "support"
        assert [p["policy_id"] for p in policies if p["city"] == fare["city"] == "NYC"
                and p["category"] == "fare" and p["effective_from"] <= trip["pickup_time"]
                < p["effective_to"]] == [fare["policy_id"]]
        predictions[case.ticket_id] = reconstruct(trip, plan, linked["points"][ref],
                                               fare, linked["payments"][ref])
    # Open the answer key only after every prediction is fixed.
    key = "disputes" if split == "holdout" else "development_disputes"
    labels = list(rows(base / "evaluation", key))
    assert len(predictions) == len(labels) == len(cases)
    assert len({a["scenario"] for a in labels}) == 10
    assert predictions == {a["case_id"]: (a["gt_decision"], a["amount"]) for a in labels}
