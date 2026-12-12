"""Small generator checks for CI. No dependency on the downloaded datasets."""

import json
import random
from collections import Counter
from datetime import datetime, timedelta

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from scripts.generate_data import (
    DatasetError, allocate, bengaluru, generate, incidents, sample_trips, traces,
)


def test_missing_input_and_existing_output(tmp_path):
    target = tmp_path / "frozen"
    with pytest.raises(DatasetError, match="trips"):
        generate(tmp_path, target, 42)
    assert not target.exists()
    target.mkdir()
    with pytest.raises(DatasetError, match="already exists"):
        generate(tmp_path, target, 42)


def test_month_sample_is_seeded_across_groups(tmp_path):
    path = tmp_path / "test.parquet"
    rows = [dict(request_datetime=datetime(2026, 1, 1, 10), pickup_datetime=datetime(2026, 1, 1, 11),
                 dropoff_datetime=datetime(2026, 1, 1, 12), PULocationID=1, DOLocationID=2,
                 base_passenger_fare=10.25, trip_time=3600, trip_miles=10.5) for _ in range(30)]
    rows[0]["PULocationID"] = 99
    rows[1]["trip_time"] = -1
    rows[2]["trip_miles"] = None
    pq.write_table(pa.Table.from_pylist(rows), path, row_group_size=5)
    anchors = {"1": (40.0, -73.0), "2": (41.0, -74.0)}

    def sample(seed):
        return sample_trips(path, anchors, random.Random(seed), 25)

    trips, stats = sample(42)
    assert (trips, stats) == sample(42)
    assert trips != sample(43)[0]
    assert len({t.provenance for t in trips}) == 25
    assert stats["rejected"] == {"no_shape": 1, "invalid_time_or_value": 1, "missing_field": 1}
    assert trips[0].pickup_time.hour == 16 and trips[0].currency == "USD"
    with pytest.raises(DatasetError, match="insufficient"):
        sample_trips(path, {}, random.Random(1), 25)


def test_trace_schedule_precedes_missing_samples():
    trip = next(bengaluru())
    trips = [trip.model_copy(update={"trip_id": f"T-{i}"}) for i in range(6)]
    plans, points = traces(trips, 650)
    assert [p["interval_seconds"] for p in plans[:4]] == [4]*4
    assert 4 < plans[-1]["interval_seconds"] <= 60
    assert sum(p["expected"] for p in plans) == len(points)+20
    assert points[5]["sequence"] > points[6]["sequence"]
    for plan in plans:
        series = [p for p in points if p["trip_id"] == plan["trip_id"]]
        assert series[0]["sequence"] == 0 and series[-1]["sequence"] == plan["expected"]-1


def test_incident_membership_is_separate(tmp_path):
    labels = tmp_path / "evaluation"
    labels.mkdir()
    events = incidents(tmp_path, labels, list(bengaluru())*2)
    assert len(events) == len({e["event_id"] for e in events}) == 600
    assert all("cause" not in e for e in events)
    assert Counter(e["zone"] for e in events if e["city"] == "Bengaluru") == {"A": 70, "B": 50}
    groups = [json.loads(line) for line in (labels / "incidents.jsonl").read_text().splitlines()]
    assert len({g["cause"] for g in groups}) == 5
    assert all(len(g["alert_ids"]) == 120 for g in groups)


def test_local_month_is_checked_before_utc_conversion(tmp_path):
    # In UTC this New York pickup is already November.
    row = dict(request_datetime=datetime(2026, 10, 31, 23, 45),
               pickup_datetime=datetime(2026, 10, 31, 23, 50),
               dropoff_datetime=datetime(2026, 11, 1, 0, 2),
               PULocationID=1, DOLocationID=2, base_passenger_fare=10.25,
               trip_time=720, trip_miles=3.5)
    path = tmp_path / "month.parquet"
    pq.write_table(pa.Table.from_pylist([row]), path)
    anchors = {"1": (40, -73), "2": (41, -74)}
    selected, _ = sample_trips(path, anchors, random.Random(1), 1, month="2026-10")
    assert selected[0].pickup_time.month == 11
    assert selected[0].trip_id == "T-NY-2026-10-0"
    with pytest.raises(DatasetError, match="insufficient"):
        sample_trips(path, anchors, random.Random(1), 1, month="2026-11")


def test_temporal_holdout_is_required(tmp_path):
    from scripts.generate_data import DEV_MONTHS

    folder = tmp_path / "nyc_tlc"
    folder.mkdir()
    for month in DEV_MONTHS:
        (folder / f"fhvhv_tripdata_{month}.parquet").touch()
    with pytest.raises(DatasetError, match="2026-10"):
        generate(tmp_path, tmp_path / "output", 42, version="v2")
    assert not (tmp_path / "output").exists()


def test_proportional_allocation_protects_rare_cells():
    assert allocate({1: 98, 2: 1, 3: 1}, 10) == {1: 8, 2: 1, 3: 1}
    assert allocate({2: 30, 1: 70}, 15) == {1: 11, 2: 4}
    for size in (1, 101):
        with pytest.raises(DatasetError):
            allocate({1: 80, 2: 20}, size)


def test_joint_strata_and_boundary_values(tmp_path):
    def record(day, hour, zone, miles, fare):
        pickup = datetime(2026, 1, day, hour)
        return dict(request_datetime=pickup-timedelta(minutes=1), pickup_datetime=pickup,
                    dropoff_datetime=pickup+timedelta(minutes=2), PULocationID=zone, DOLocationID=1,
                    base_passenger_fare=fare, trip_time=120, trip_miles=miles)

    # Friday morning, Saturday at the end of morning peak and Sunday evening.
    first = record(2, 7, 1, 1.9, 14.99)
    rows = ([first]*70 + [record(3, 10, 2, 2.0, 15.0)]*29 +
            [record(4, 18, 2, 8.0, 35.0), record(4, 19, 3, 8.0, 35.0),
             first | {"base_passenger_fare": None}, first | {"trip_miles": float("nan")},
             first | {"pickup_datetime": datetime(2025, 12, 1)}])
    path = tmp_path / "example.parquet"
    pq.write_table(pa.Table.from_pylist(rows), path, row_group_size=17)
    anchors = {"1": (40, -73), "2": (41, -74)}

    def draw(seed):
        return sample_trips(path, anchors, random.Random(seed), 10, month="2026-01", stratified=True)

    trips, stats = draw(42)
    assert stats["eligible"] == 100 and stats["excluded"] == 4
    assert stats["cells"] == {
        "high/peak/weekday/short/low": {"population": 70, "selected": 7},
        "lower/off_peak/weekend/medium/mid": {"population": 29, "selected": 2},
        "lower/peak/weekend/long/high": {"population": 1, "selected": 1},
    }
    assert len({t.trip_id for t in trips}) == 10
    assert Counter(t.trip_miles for t in trips) == {1.9: 7, 2: 2, 8: 1}
    assert draw(42) == (trips, stats)
    assert draw(43)[0] != trips
