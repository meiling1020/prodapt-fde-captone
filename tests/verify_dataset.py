"""Explicit local checks for frozen datasets. Regular CI uses small test_data fixtures."""

import json
from collections import Counter, defaultdict
from datetime import datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

import pytest

from scripts.generate_data import DATA_DIR, digest

ROOT = DATA_DIR / "generated"
NY = ZoneInfo("America/New_York")
MONTHS = {"development": ("2025-10", "2026-01", "2026-04", "2026-07"), "holdout": ("2026-10",)}
# Pin each version independently so changing a file and its manifest still fails.
FROZEN = {
    "v1": "476fb266048cf83a9e669b140a983cb5039e9c7906498dbc7b37a4b254ec639f",
    "v2": "c753d25ccd99dea05ee192d95391da4a05c438720bb269e9a4bd571dd4412e7d",
    "v3": "0c8354604aa20c436742160ac63fa5ab24c93109e43ef9b01879d9a948b0775e",
    "v4": "acf487b25c61159804661ac35d7bccc395d2b130f2bf5a95ac5f93adb4ca9444",
}


def rows(folder, name):
    with (folder / f"{name}.jsonl").open(encoding="utf-8") as stream:
        for line in stream:
            yield json.loads(line)


def manifest(version):
    path = ROOT / version / "manifest.json"
    assert digest(path) == FROZEN[version]
    return json.loads(path.read_text())


@pytest.mark.parametrize("version", FROZEN)
def test_frozen_files_and_record_budget(version):
    base = ROOT / version
    meta = manifest(version)
    actual = {str(p.relative_to(base)): digest(p) for p in base.rglob("*")
              if p.is_file() and p != base / "manifest.json"}
    assert actual == meta["hashes"]
    if version != "v1":
        assert meta["dataset_version"] == version
    if version == "v2":
        for name, expected in meta["sources"].items():
            assert digest(DATA_DIR / "raw" / name) == expected
        for sample in meta["sampling"].values():
            assert sample["candidates"] - sum(sample["rejected"].values()) - sample["unused_valid"] == 10_000

    dev, held = base / "development", base / "holdout"
    counts = Counter()
    for folder in (dev, held):
        for file in folder.glob("*.jsonl"):
            for record in rows(folder, file.stem):
                # Support records carry an empty severity field from TicketRecord.
                unexpected = {"gt_decision", "cause", "issue", "answerable"} & record.keys()
                if version == "v4":
                    unexpected |= {"scenario", "justified", "anomaly", "gt_amount"} & record.keys()
                has_severity = record.get("severity") is not None
                assert not unexpected and not has_severity
                counts[file.stem] += 1
    assert counts == meta["counts"]
    assert counts.total() == meta["total"] == {"v1": 99559, "v2": 109495, "v3": 109258, "v4": 112901}[version]
    assert counts["zones"] == 265 and counts["documents"] == 200 and counts["policies"] == 20
    assert counts["trips"] == (40003 if version == "v1" else 50003) and counts["tickets"] == 20000 and counts["safety"] == 300
    for folder in (dev, held):
        assert all((folder / r["file"]).is_file() for r in rows(folder, "documents"))
    assert all((dev / r["file"]).read_bytes().startswith(b"%PDF") for r in rows(dev, "policies"))


@pytest.mark.parametrize("version", FROZEN)
def test_linked_splits_and_incident_counts(version):
    base = ROOT / version
    dev, held, labels = base / "development", base / "holdout", base / "evaluation"
    training, evaluation = [{r["trip_id"] for r in rows(f, "trips")} for f in (dev, held)]
    assert training.isdisjoint(evaluation)
    expected = (39_853, 150) if version == "v1" else (40_003, 10_000)
    assert (len(training), len(evaluation)) == expected
    for folder, ids in ((dev, training), (held, evaluation)):
        for file in folder.glob("*.jsonl"):
            for record in rows(folder, file.stem):
                if "trip_id" in record:
                    assert record["trip_id"] in ids
    disputes = {r["trip_id"] for r in rows(held, "disputes")}
    safety = {r["trip_id"] for r in rows(held, "safety")}
    assert len(disputes) == 50 and len(safety) == 100 and disputes.isdisjoint(safety)
    tickets = list(rows(dev, "tickets"))
    assert all(r["trip_id"] in training for r in tickets)
    assert Counter(r["zone"] for r in tickets if r["city"] == "Bengaluru") == {"A": 1400, "B": 1000}
    assert sorted(Counter(a["service"] for a in rows(dev, "alerts")).values()) == [120]*5
    assert len(list(rows(labels, "incidents"))) == 5
    assert Counter(r["severity"] for r in rows(labels, "safety")) == dict.fromkeys(["S1","S2","S3","S4"], 25)
    assert Counter(r["answerable"] for r in rows(labels, "questions")) == {True: 50, False: 20}
    for name in ("disputes", "documents"):
        assert len(list(rows(labels, name))) == 50


def test_v1_schedules_and_endpoints():
    dev = ROOT / "v1/development"
    plans = list(rows(dev, "traces"))
    assert Counter(r["interval_seconds"] for r in plans) == {4: 4, 42: 1996}
    series = defaultdict(set)
    for point in rows(dev, "points"):
        series[point["trip_id"]].add(point["sequence"])
    gaps = 0
    for plan in plans:
        indices = series[plan["trip_id"]]
        assert min(indices) == 0 and max(indices) == plan["expected"]-1
        gaps += plan["expected"] - len(indices)
    assert gaps == 20


def test_v1_development_privacy_boundary():
    """Use only the frozen development inputs. No holdout labels are needed."""
    from io import BytesIO
    from PIL import Image
    from app.security.images import protected_png
    from app.security.privacy import protected_payload

    dev = ROOT / "v1/development"
    meta = manifest("v1")
    reviewed = {value: "licence-v1" for name, value in meta["hashes"].items()
                if name.startswith("development/") and name.endswith(".png")}
    checked = 0
    for document in rows(dev, "documents"):
        source = (dev / document["file"]).read_bytes()
        masked = protected_png(source, reviewed=reviewed)
        with Image.open(BytesIO(masked)) as result:
            assert not result.info and result.crop((0, 80, 800, 320)).getbbox() is None
        checked += 1
    assert checked == 100

    # Exercise both text and nested metadata. Only report the number of leaks.
    probe = next(rows(dev, "privacy"))
    markers = [probe["phone"], probe["saved_place"], *map(str, probe["latlon"])]
    for sink in ("model_input", "model_output", "embedding", "vector", "telemetry"):
        payload = protected_payload("fare " + json.dumps(probe),
                                    {"access_label": "support", "details": probe}, destination=sink)
        leaks = sum(marker in json.dumps(payload) for marker in markers)
        assert leaks == 0


@pytest.mark.parametrize("version", ["v2", "v3", "v4"])
def test_months_and_identity_isolation(version):
    seen = {field: set() for field in ("trip_id", "rider_id", "driver_id", "provenance")}
    for split, months in MONTHS.items():
        folder = ROOT / version / split
        counts = Counter()
        for row in rows(folder, "trips"):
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


def test_v3_exported_monthly_quotas():
    stats = manifest("v3")["sampling"]
    for split, months in MONTHS.items():
        folder = ROOT / "v3" / split
        cells = {month: Counter() for month in months}
        for row in rows(folder, "trips"):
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


def test_cross_version_isolation():
    # This check intentionally needs the original three versions. Single-version runs
    # select only the applicable tests with pytest -k v1, -k v2 or -k v3.
    assert manifest("v3")["sources"] == manifest("v2")["sources"]
    old_test = {r["provenance"] for v in ("v1", "v2") for r in rows(ROOT / v / "holdout", "trips")}
    assert old_test.isdisjoint(r["provenance"] for r in rows(ROOT / "v3/development", "trips"))


def test_v4_replay_and_lineage(tmp_path):
    from scripts.enrich_data import enrich

    meta = manifest("v4")
    parent = manifest("v3")
    assert meta["parent_sha256"] == FROZEN["v3"]
    for key in ("sampling", "sources", "temporal_split", "stratification"):
        assert meta[key] == parent[key]
    for split in MONTHS:
        key = split + "/trips.jsonl"
        assert meta["hashes"][key] == parent["hashes"][key]
    replay = tmp_path / "replay"
    assert enrich(replay) == meta
    assert digest(replay / "manifest.json") == FROZEN["v4"]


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

    base = ROOT / "v4"
    folder = base / split
    cases = [TicketRecord.model_validate(r) for r in rows(folder, "disputes")]
    ids = {c.trip_id for c in cases}
    assert len(ids) == len(cases) == (10 if split == "development" else 50)
    assert ids.isdisjoint(s["trip_id"] for s in rows(folder, "safety"))
    if split == "holdout":
        assert ids == {c["trip_id"] for c in rows(ROOT / "v3/holdout", "disputes")}
    linked = {}
    for name in ("trips", "traces", "points", "payments", "fares"):
        linked[name] = defaultdict(list)
        for r in rows(folder, name):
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
