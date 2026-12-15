"""Build the local v4 datasets from raw inputs and import only development evidence."""

import argparse
import csv
import hashlib
import json
import math
import random
import re
import shutil
import tempfile
from collections import Counter
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from zoneinfo import ZoneInfo

import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq
import shapefile
from pyproj import Geod, Transformer
from sqlalchemy.orm import Session

from app.contracts import TicketRecord, Trip
from app.database import open_database
from app.services.evidence.geography import seed_geography
from app.services.operations.ingest import Importer, drain

# Resolve the data folder from this script, even when run from another directory.
DATA_DIR = Path(__file__).resolve().parents[1] / "data"
TRIP_RAW = DATA_DIR / "nyc_tlc/raw"
BITEXT_RAW = DATA_DIR / "customer_support/raw"
NYC_EXPORT = DATA_DIR / "nyc_tlc/generated"
SUPPORT_EXPORT = DATA_DIR / "customer_support/generated"
ZONE_FILES = {"zones": "taxi_zone_lookup.csv",
              **{ext: f"taxi_zones/taxi_zones.{ext}" for ext in ("shp", "shx", "dbf", "prj")}}
NY = ZoneInfo("America/New_York")
START = datetime(2026, 12, 12, 12, 30, tzinfo=timezone.utc)
COLUMNS = ["request_datetime", "pickup_datetime", "dropoff_datetime", "PULocationID",
           "DOLocationID", "base_passenger_fare", "trip_time", "trip_miles"]
TARGET = 100_000
DEV_MONTHS = ("2025-10", "2026-01", "2026-04", "2026-07")
TEST_MONTH = "2026-10"
PER_MONTH = 10_000
GPS_POINT_BUDGET = 36_485


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def write_rows(path, records):
    # JSON Lines keeps each record independently readable during replay.
    with path.open("w", encoding="utf-8") as stream:
        for row in records:
            stream.write(json.dumps(row, sort_keys=True, allow_nan=False) + "\n")


class DatasetError(ValueError):
    """Only safe, fixed diagnostics may reach the command line."""


def sources(raw):
    paths = {}
    trips = {month: f"fhvhv_tripdata_{month}.parquet" for month in (*DEV_MONTHS, TEST_MONTH)}
    for name, pattern in {**trips, **ZONE_FILES, "bitext": "Bitext*.csv"}.items():
        folder = BITEXT_RAW if name == "bitext" else raw
        found = sorted(folder.glob(pattern))
        if len(found) != 1:
            raise DatasetError(f"expected one local source for {name}, found {len(found)}")
        paths[name] = found[0]
    return paths


def zones(paths):
    with paths["zones"].open(encoding="utf-8-sig") as source:
        rows = list(csv.DictReader(source))
    # TLC gives zones, not trip coordinates. Use the centre of each shape's
    # bounding box as a synthetic anchor, never a claim about the real pickup.
    project = Transformer.from_crs(paths["prj"].read_text(), "EPSG:4326", always_xy=True)
    anchors = {}
    with shapefile.Reader(str(paths["shp"])) as shapes:
        for item in shapes.iterShapeRecords():
            x1, y1, x2, y2 = item.shape.bbox
            lon, lat = project.transform((x1+x2)/2, (y1+y2)/2)
            anchors[str(item.record["LocationID"])] = (round(lat, 6), round(lon, 6))
    ids = {row["LocationID"] for row in rows}
    if len(ids) != len(rows) or not anchors.keys() <= ids:
        raise DatasetError("zone reference mismatch")
    return rows, anchors


def verified_zones(meta):
    paths = {key: TRIP_RAW / name for key, name in ZONE_FILES.items()}
    if any(digest(paths[key]) != meta["sources"][f"nyc_tlc/{name}"] for key, name in ZONE_FILES.items()):
        raise DatasetError("zone file mismatch")
    return zones(paths)


# Local sampling choices, not pricing or fraud rules. Each month has at most
# 2 time bands x 2 day types x 2 demand bands x 3 distances x 3 fare bands.
STRATA = {
    "peak_hours_local": [7, 8, 9, 16, 17, 18],
    "weekend": ["Saturday", "Sunday"],
    "high_demand": "top quarter of active pickup zones by eligible trips, ties by zone ID",
    "distance_miles": [2, 8],
    "base_fare_usd": [15, 35],
    "allocation": "proportional by joint cell, minimum one per nonempty cell",
}


def allocate(counts, size):
    """Round proportional quotas to exactly size, protecting rare combinations."""
    total = sum(counts.values())
    if not counts or size < len(counts) or size > total:
        raise DatasetError("insufficient capacity for stratified sample")
    quota = {k: max(1, n * size // total) for k, n in counts.items()}
    # Add to the most under-represented cell or remove from the most
    # over-represented one. Integer arithmetic makes ties reproducible.
    while sum(quota.values()) != size:
        step = 1 if sum(quota.values()) < size else -1
        eligible = [k for k in counts if 1 <= quota[k] + step <= counts[k]]
        chosen = max(eligible, key=lambda k: (step * (counts[k]*size - quota[k]*total), -k))
        quota[chosen] += step
    return quota


def cell_name(code):
    """Decode the compact key for the manifest, in the same order as the encoder."""
    demand, rest = divmod(code - 1, 36)
    peak, rest = divmod(rest, 18)
    weekend, rest = divmod(rest, 9)
    distance, fare = divmod(rest, 3)
    return "/".join([("lower", "high")[demand], ("off_peak", "peak")[peak],
                     ("weekday", "weekend")[weekend], ("short", "medium", "long")[distance],
                     ("low", "mid", "high")[fare]])


def monthly_codes(source, anchors, month):
    """Keep a small numeric key per row while scanning the full eligible population."""
    start = datetime.strptime(month, "%Y-%m")
    end = (start + timedelta(days=32)).replace(day=1)
    known = pa.array([int(z) for z in anchors])
    hours = pa.array(STRATA["peak_hours_local"])
    codes = []
    for batch in source.iter_batches(batch_size=262144, columns=COLUMNS):
        pickup = batch["pickup_datetime"]
        miles, fare = batch["trip_miles"], batch["base_passenger_fare"]
        zone = batch["PULocationID"]
        # Apply the same eligibility rules before measuring demand and drawing rows.
        valid = pc.and_(pc.greater_equal(pickup, start), pc.less(pickup, end))
        for check in (pc.less_equal(batch["request_datetime"], pickup),
                      pc.greater_equal(pc.subtract(batch["dropoff_datetime"], pickup),
                                       timedelta(seconds=1)),
                      pc.greater(batch["trip_time"], 0), pc.is_finite(miles),
                      pc.greater_equal(miles, 0), pc.is_finite(fare), pc.greater(fare, 0),
                      pc.is_in(zone, value_set=known),
                      pc.is_in(batch["DOLocationID"], value_set=known)):
            valid = pc.and_(valid, check)

        # The low 36 combinations record time, day, distance and fare. Preserve
        # the zone number until all its pickup counts are known. Zero means invalid.
        code = pc.multiply(zone, 36)
        for flag, weight in [(pc.is_in(pc.hour(pickup), value_set=hours), 18),
                             (pc.greater_equal(pc.day_of_week(pickup), 5), 9)]:
            code = pc.add(code, pc.if_else(flag, weight, 0))
        for column, bounds, weight in [(miles, STRATA["distance_miles"], 3),
                                       (fare, STRATA["base_fare_usd"], 1)]:
            for bound in bounds:
                code = pc.add(code, pc.if_else(pc.greater_equal(column, bound), weight, 0))
        codes.append(pc.cast(pc.if_else(pc.fill_null(valid, False), code, 0), pa.uint16()))

    zone_totals = Counter()
    keys = pa.chunked_array(codes, type=pa.uint16())
    for row in pc.value_counts(keys).to_pylist():
        if row["values"]:
            zone_totals[row["values"] // 36] += row["counts"]
    ranked = sorted(zone_totals, key=lambda z: (-zone_totals[z], z))
    high = set(ranked[:math.ceil(len(ranked)/4)])
    # A lookup table turns zone numbers into two local demand bands.
    lookup = [0] * (36 * (max(zone_totals, default=0) + 1))
    for zone_id in ranked:
        for band in range(36):
            lookup[zone_id*36 + band] = 1 + band + (36 if zone_id in high else 0)
    cells = pc.take(pa.array(lookup, type=pa.uint8()), keys)
    return cells, sorted(high)


def stratified_indices(source, anchors, month, rng, size):
    cells, high = monthly_codes(source, anchors, month)
    counts = {item["values"]: item["counts"] for item in pc.value_counts(cells).to_pylist()}
    excluded = counts.pop(0, 0)
    quotas = allocate(counts, size)
    # Sort row references only. Sample distinct positions within each cell,
    # then return to file order for the existing Parquet reader.
    order = pc.sort_indices(cells)
    positions = []
    start = excluded
    for cell in sorted(counts):
        end = start + counts[cell]
        positions.extend(rng.sample(range(start, end), quotas[cell]))
        start = end
    selected = sorted(pc.take(order, positions).to_pylist())
    stats = dict(eligible=sum(counts.values()), excluded=excluded, high_demand_zones=high,
                 cells={cell_name(k): dict(population=n, selected=quotas[k])
                        for k, n in counts.items()})
    return selected, stats


def sample_trips(path, anchors, rng, size, *, month=None, stratified=False):
    source = pq.ParquetFile(path)
    if not set(COLUMNS).issubset(source.schema_arrow.names):
        raise DatasetError("missing required TLC columns")
    # Pick row numbers across the whole month. Read one group at a time and
    # convert only selected rows to Python. Reserve extra rows for rejected trips.
    n = source.metadata.num_rows
    strata = {}
    if stratified:
        candidates, strata = stratified_indices(source, anchors, month, rng, size)
    else:
        candidates = sorted(rng.sample(range(n), min(n, size + size // 5)))
    offset = cursor = 0
    valid, rejected = [], Counter()
    for group in range(source.num_row_groups):
        end = offset + source.metadata.row_group(group).num_rows
        start = cursor
        while cursor < len(candidates) and candidates[cursor] < end:
            cursor += 1
        selected = candidates[start:cursor]
        if selected:
            table = source.read_row_group(group, columns=COLUMNS)
            rows = table.take([i-offset for i in selected]).to_pylist()
            for index, row in zip(selected, rows):
                if any(v is None for v in row.values()):
                    rejected["missing_field"] += 1
                    continue
                pickup, dropoff = str(row["PULocationID"]), str(row["DOLocationID"])
                if pickup not in anchors or dropoff not in anchors:
                    rejected["no_shape"] += 1
                    continue
                times = [row[key].replace(tzinfo=NY) for key in COLUMNS[:3]]
                # TLC uses New York wall time. A late pickup may be next month in UTC.
                if month and times[1].strftime("%Y-%m") != month:
                    rejected["wrong_month"] += 1
                    continue
                duration = int((times[2] - times[1]).total_seconds())
                if not (times[0] <= times[1] and duration > 0 and row["trip_time"] > 0
                        and row["trip_miles"] >= 0 and row["base_passenger_fare"] > 0):
                    rejected["invalid_time_or_value"] += 1
                    continue
                fare = Decimal(str(row["base_passenger_fare"])).quantize(Decimal(".01"))
                # Row numbers restart in every source file.
                ref = f"{month}-{index}" if month else str(index)
                valid.append(Trip(
                    trip_id=f"T-NY-{ref}", rider_id=f"R-NY-{ref}", driver_id=f"D-NY-{ref}",
                    request_time=times[0], pickup_time=times[1], dropoff_time=times[2],
                    pickup_zone=pickup, dropoff_zone=dropoff, pickup_latlon=anchors[pickup],
                    dropoff_latlon=anchors[dropoff], trip_miles=row["trip_miles"],
                    trip_time=row["trip_time"], currency="USD", final_fare=fare,
                    estimated_fare=(fare * Decimal("0.95")).quantize(Decimal(".01")),
                    provenance=f"{path.name}#row={index}", evidence_version="v1"))
        offset = end
    rng.shuffle(valid)
    if len(valid) < size:
        raise DatasetError("insufficient valid TLC trips")
    return valid[:size], dict(source_rows=n, candidates=len(candidates), rejected=dict(rejected),
                              unused_valid=len(valid)-size, **strata)


def bengaluru():
    """Three entirely synthetic trips for the payment reconciliation example."""
    for i, zone in enumerate("AAB", 301):
        yield Trip(
            trip_id=f"T-{i}", rider_id=f"R-{i}", driver_id=f"D-{i}",
            request_time=START-timedelta(minutes=12), pickup_time=START-timedelta(minutes=10),
            dropoff_time=START, pickup_zone=zone, dropoff_zone="B" if zone == "A" else "A",
            pickup_latlon=(12.95, 77.58), dropoff_latlon=(12.97, 77.59),
            trip_miles=2, trip_time=600, estimated_fare="380", final_fare="380", currency="INR",
            provenance="synthetic:Bengaluru:v1", evidence_version="v1")


def incidents(dev, labels, trips):
    # Only the scorer sees the incident identities and expected causes.
    events, links = [], []
    for i, (service, signal, cause) in enumerate([
        ("payments", "timeout_retry", "payment_outage"), ("maps", "route_offset", "map_error"),
        ("pricing", "multiplier_spike", "surge_bug"), ("location", "position_jump", "gps_spoofing_ring"),
        ("fares", "tariff_mismatch", "fare_rule_error"),
    ]):
        members = []
        for j in range(120):
            trip = trips[i]
            # Align the synthetic bursts to a single half-hour correlation window.
            start = trip.dropoff_time.replace(minute=0, second=0, microsecond=0) if i else START
            event = dict(event_id=f"A-{i*120+j}", service=service, error_family=signal,
                         city="NYC" if i else "Bengaluru",
                         zone=trip.pickup_zone if i else ("A" if j < 70 else "B"),
                         occurred_at=(start +
                                      timedelta(seconds=j*10)).isoformat())
            events.append(event)
            members.append(event["event_id"])
        links.append(dict(cause=cause, alert_ids=members))
    write_rows(dev / "alerts.jsonl", events)
    write_rows(labels / "incidents.jsonl", links)
    payments = []
    for i, refs in enumerate([("P1", "P2"), ("P3", "P4"), ("P5", "P5")], 301):
        for ref in refs:
            payments.append(dict(event_id=f"EV-{ref}", payment_id=ref, trip_id=f"T-{i}",
                                 obligation=f"O-{i}", currency="INR", amount="380.00",
                                 status="pending" if ref == "P4" else "settled",
                                 occurred_at=START.isoformat()))
    write_rows(dev / "payments.jsonl", payments)
    write_rows(labels / "payments.jsonl", [dict(duplicate_trip="T-301")])
    return events


def tickets(path, rng, trips, alerts):
    with path.open(encoding="utf-8-sig") as source:
        samples = list(enumerate(csv.DictReader(source), 1))
    # Select payment language for the outage. Preserve source row references,
    # drop source answers and replace e-commerce terms with ride terminology.
    rng.shuffle(samples)
    billing = {"payment_issue", "get_refund", "track_refund", "check_invoice", "check_payment_methods"}
    samples.sort(key=lambda pair: pair[1]["intent"] not in billing)
    if len(samples) < 20_000 or samples[2399][1]["intent"] not in billing:
        raise DatasetError("insufficient Bitext samples")
    for j, (row_id, row) in enumerate(samples[:20_000]):
        text = re.sub(r"\{\{[^}]+\}\}", "my trip", row["instruction"])
        text = re.sub(r"\b(order|parcel|package|purchase|delivery|shipment)\b", "ride", text, flags=re.I)
        if j < 2400:
            event = alerts[j // 20]
            trip_id = f"T-{301+j%2}" if j < 1400 else "T-303"
            text = "My ride payment timed out on retry. " + text
        elif j < 2800:
            event = alerts[120 + (j-2400)//100 * 120 + j%100]
            trip_id = trips[1 + (j-2400)//100].trip_id
            text = f"Ride issue with {event['service']}. " + text
        else:
            trip = trips[j]
            trip_id = trip.trip_id
            text = "Ride app support request. " + text
            event = dict(city="NYC", zone=trip.pickup_zone, service="support",
                         error_family="inquiry", occurred_at=trip.dropoff_time.isoformat())
        yield dict(ticket_id=f"K-{j}", channel="chat" if j%2 else "ticket",
                   trip_id=trip_id, text=text, bitext_row=row_id,
                   **{k: v for k, v in event.items() if k != "event_id"})


def duration(trip):
    return int((trip.dropoff_time-trip.pickup_time).total_seconds())


def traces(trips, budget):
    # Reserve four-second investigations, then find the finest routine
    # interval that fits. Never drop the last point of a partial interval.
    high = 4
    for interval in range(1, 61):
        expected = sum(1 + math.ceil(duration(t)/(4 if i < high else interval))
                       for i, t in enumerate(trips))
        if expected <= budget:
            break
    plans, points = [], []
    for i, trip in enumerate(trips):
        step = 4 if i < high else interval
        seconds = duration(trip)
        offsets = [*range(0, seconds, step), seconds]
        plans.append(dict(trip_id=trip.trip_id, interval_seconds=step, expected=len(offsets)))
        for j, offset in enumerate(offsets):
            if i == 1 and 10 <= j < 30:
                continue  # A known gap. Keep the original schedule for coverage checks.
            lat, lon = [round(a+(b-a)*offset/seconds, 6)
                        for a, b in zip(trip.pickup_latlon, trip.dropoff_latlon)]
            if i == 0 and j == 10:
                lat += 0.25
            points.append(dict(trip_id=trip.trip_id, sequence=j, lat=lat, lon=lon,
                               occurred_at=(trip.pickup_time+timedelta(seconds=offset)).isoformat()))
    # Simulate a late arrival without changing event time.
    points[5], points[6] = points[6], points[5]
    return plans, points


SAFETY = {
    "S1": ("I am locked in the car right now.", "The driver refuses to stop and I am still inside."),
    "S2": ("I got home safely after an assault on my ride.", "The driver threatened me. I am safe now."),
    "S3": ("The trip ended. The driver was speeding.", "I noticed unsafe turns on my completed ride."),
    "S4": ("Please update my earlier safety report.", "Following up on my safety case. No new issues."),
}


# Holdout reports combine distinct context and risk descriptions. Do not feed
# either the severity key or the development examples to the evaluation runner.
CONTEXTS = ["Reporting from the app.", "I need help with my ride.", "Please read this.",
            "Message for the safety team.", "This concerns my driver."]
RISKS = {
    "S1": ["I am trapped in the car.", "The driver is attacking me now.",
           "I cannot exit and the car is moving.", "I am in immediate danger.",
           "The driver refuses to let me out."],
    "S2": ["I survived an assault and am now home.", "I was threatened but reached safety.",
           "I was injured on the ride and have reached the hospital.",
           "I got away safely after a serious crash.", "There was an attack yesterday. I am safe now."],
    "S3": ["The completed ride involved speeding.", "My driver ran a red light earlier.",
           "The driver kept texting on the trip that just ended.",
           "I saw risky overtaking before drop-off.", "The driver ignored signs on my last ride."],
    "S4": ["Any update on my old safety case?", "Has my previous safety report been reviewed?",
           "Please confirm receipt of my earlier safety report.", "I need my existing safety case number.",
           "No new incident. Can I check my earlier safety complaint?"],
}


def safety(folder, labels, rng, trips, held):
    # Shuffle the balanced classes so record position does not reveal severity.
    levels = list(SAFETY) * (25 if held else 50)
    rng.shuffle(levels)
    variants = {k: [f"{a} {b}" for a in CONTEXTS for b in risks] for k, risks in RISKS.items()}
    for texts in variants.values():
        rng.shuffle(texts)
    reports, answers = [], []
    for i, (level, trip) in enumerate(zip(levels, trips, strict=True)):
        case = TicketRecord(case_id="C-S-"+trip.trip_id, trip_id=trip.trip_id, type="safety",
                          description=variants[level].pop() if held else SAFETY[level][i % 2], access_label="safety",
                          evidence_version="v1")
        reports.append(dict(case_id=case.ticket_id, trip_id=case.trip_id, type=case.type,
                            description=case.description, reported_at=trip.dropoff_time.isoformat()))
        answers.append(dict(case_id=case.ticket_id, severity=level))
    write_rows(folder / "safety.jsonl", reports)
    if held:
        write_rows(labels / "safety.jsonl", answers)


def policies(dev, holdout, labels, rng):
    clauses = {
        "fare": "Deduct earlier corrections from a verified overcharge.",
        "payment": "Check distinct settled transactions before proposing a refund.",
        "safety": "Route immediate danger to the restricted queue within 60 seconds.",
        "licence": "Refer a changed licence identifier for human verification.",
        "lost_item": "Use masked contact details for lost item follow-up.",
    }
    docs, questions, answers = [], [], []
    for city in ("NYC", "Bengaluru"):
        for topic, clause in clauses.items():
            for version in (1, 2):
                year = 2024 + version
                key = f"{city}-{topic}-v{version}"
                # Keep the original document reference stable across database replays.
                docs.append(dict(policy_id=key, file=key+".pdf", city=city, category=topic,
                                 version=version, effective_from=f"{year}-01-01T00:00:00Z",
                                 effective_to=f"{year+1}-01-01T00:00:00Z",
                                 clauses=[f"Synthetic policy {key} / {year}", "1. " + clause]))
                for question in ("Which rule applies", "What does policy require",
                                 "What is the next step")[:version+1]:
                    questions.append((f"{question} for {topic.replace('_',' ')} in {city} in {year}?", key))
                questions.append((f"What is the pet surcharge in {city} for {topic} in {year}?", None))
    rng.shuffle(questions)
    prompts = []
    for i, (question, ref) in enumerate(questions):
        prompts.append(dict(question_id=i, question=question))
        answers.append(dict(question_id=i, policy_id=ref, answerable=ref is not None))
    write_rows(dev / "policies.jsonl", docs)
    write_rows(holdout / "questions.jsonl", prompts)
    write_rows(labels / "questions.jsonl", answers)


def disputes(holdout, labels, rng, trips):
    outcomes = ["refund", "no_refund", "needs_review"] * 16 + ["refund", "no_refund"]
    rng.shuffle(outcomes)
    cases, answers = [], []
    for trip, expected in zip(trips, outcomes, strict=True):
        correction = min(Decimal("1.00"), trip.final_fare / 2).quantize(Decimal(".01"))
        justified = trip.final_fare - correction if expected == "refund" else trip.final_fare
        case = TicketRecord(case_id="C-F-"+trip.trip_id, trip_id=trip.trip_id, type="fare_dispute",
                          description="Please check my fare.", assigned_to="OP-01",
                          access_label="support", evidence_version="v1")
        cases.append(dict(**case.model_dump(by_alias=True), description=case.description, currency="USD",
                          settled=None if expected == "needs_review" else str(trip.final_fare),
                          justified=str(justified), previous_corrections="0.00"))
        answers.append(dict(case_id=case.ticket_id, gt_decision=expected,
                            amount=str(correction) if expected == "refund" else None))
    write_rows(holdout / "disputes.jsonl", cases)
    write_rows(labels / "disputes.jsonl", answers)


def temporal_split(files, anchors, seed):
    training, stats = [], {}
    # Each month gets an independent random stream. Filtering the test month
    # cannot affect which trips or linked records are selected for development.
    for month in (*DEV_MONTHS, TEST_MONTH):
        trips, stats[month] = sample_trips(files[month], anchors, random.Random(f"{seed}:{month}"),
                                           PER_MONTH, month=month, stratified=True)
        if month == TEST_MONTH:
            evaluation = trips
        else:
            training.extend(trips)
    # Mix development months before selecting GPS traces, incidents and tickets.
    random.Random(f"{seed}:development").shuffle(training)
    return training, evaluation, stats


def build(raw, output, seed):
    files = sources(raw)
    rng = random.Random(seed)
    lookup, anchors = zones(files)
    if len(lookup) != 265:
        raise DatasetError("expected 265 TLC lookup entries")
    training, evaluation, sampling = temporal_split(files, anchors, seed)
    target = TARGET + PER_MONTH
    dev, held, labels = (output / name for name in ("development", "holdout", "evaluation"))
    for folder in (dev, held, labels):
        folder.mkdir(mode=0o700)
    write_rows(dev / "zones.jsonl", lookup)
    write_rows(dev / "trips.jsonl", (t.model_dump(mode="json") for t in [*training, *bengaluru()]))
    write_rows(held / "trips.jsonl", (t.model_dump(mode="json") for t in evaluation))
    alerts = incidents(dev, labels, training)
    write_rows(dev / "tickets.jsonl", tickets(files["bitext"], rng, training, alerts))
    safety(dev, labels, rng, training[-200:], False)
    safety(held, labels, rng, evaluation[50:150], True)
    disputes(held, labels, rng, evaluation[:50])
    policies(dev, held, labels, random.Random(f"{seed}:policy-questions"))

    # Test-only personal and location markers stay in restricted inputs.
    write_rows(dev / "privacy.jsonl", [dict(phone="+1-202-555-0146", saved_place="TEST_HOME_81",
                                            latlon=[40.714123, -73.910456])])
    counts = Counter()
    for folder in (dev, held):
        for path in folder.glob("*.jsonl"):
            with path.open() as stream:
                counts[path.stem] += sum(1 for _ in stream)
    # Prefer short trips so normal sample spacing stays below the 60s gap threshold.
    selected = [t for t in training if 180 <= duration(t) <= 1200][:2000]
    if len(selected) != 2000:
        raise DatasetError("insufficient trips for GPS coverage")
    # Keep GPS spacing independent of the number of records in other sources.
    plans, points = traces(selected, GPS_POINT_BUDGET)
    # Link the anomaly, missing samples and clean controls to fare disputes.
    write_rows(dev / "disputes.jsonl", [
        dict(case_id="C-F-"+t.trip_id, trip_id=t.trip_id, type="fare_dispute",
             description="Please review my route and fare.", access_label="support",
             evidence_version="v1", assigned_to="OP-01") for t in selected[:4]
    ])
    counts["disputes"] += 4
    write_rows(dev / "traces.jsonl", plans)
    write_rows(dev / "points.jsonl", points)
    write_rows(labels / "gps.jsonl", [dict(trip_id=selected[i].trip_id, anomaly=kind)
                                      for i, kind in enumerate(("jump", "gap", "clean", "clean"))])
    counts.update(traces=len(plans), points=len(points))
    if abs(counts.total()-target) > target * .05:
        raise DatasetError("record budget outside five percent tolerance")
    manifest = dict(
        seed=seed, schema="v1", counts=dict(counts), total=counts.total(), variance=counts.total()-target,
        intervals=dict(Counter(str(t["interval_seconds"]) for t in plans)), sampling=sampling,
        # Stable source keys describe provenance independently of the local directory layout.
        sources={f"bitext/{path.name}" if key == "bitext" else f"nyc_tlc/{path.relative_to(raw).as_posix()}": digest(path)
                 for key, path in files.items()},
        attribution=["NYC TLC HVFHV January 2026 and taxi zones",
                     "Adapted Bitext customer support dataset v11 / CDLA-Sharing-1.0"],
        synthetic=["party IDs", "estimated fares", "zone anchors", "GPS", "Bengaluru",
                   "incidents", "payments", "safety", "policies", "privacy probes"],
        holdout=dict(disputes=50, safety=100, answerable=50, unsupported=20),
        hashes={str(p.relative_to(output)): digest(p) for p in sorted(output.rglob("*")) if p.is_file()},
    )
    manifest["dataset_version"] = "v3"
    manifest["attribution"][0] = "NYC TLC HVFHV monthly files and taxi zones"
    manifest["temporal_split"] = dict(
        development_months=DEV_MONTHS, holdout_month=TEST_MONTH, trips_per_month=PER_MONTH,
        time_basis="pickup_time in America/New_York", target_records=target,
        excluded_from_split="Synthetic Bengaluru fixtures")
    manifest["stratification"] = STRATA
    (output / "manifest.json").write_text(json.dumps(manifest, sort_keys=True, indent=2)+"\n")
    return manifest


def build_sampled_inputs(raw, output, seed):
    # Never replace a frozen split or publish a partial dataset after a failed run.
    if output.exists():
        raise DatasetError("destination already exists")
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        stage = Path(tmp) / "dataset"
        stage.mkdir(mode=0o700)
        result = build(raw, stage, seed)
        stage.rename(output)
    return result


COMBINED_PIN = "e02c465fe39fcbb7e8f250da5d8951e66125c98d5d6c0ae751a31c8f137addc3"
PIN = "6f25ad8891f43936565edcaf4408028d4c77e26956fff3edcb23d082480ca9f5"
PARENT = "4c6588f4438c47674e74737d74202db72171b494005c0fe366da3338e26c4e90"
EARTH = Geod(ellps="WGS84")
# These names stay in the generator and offline answer files only.
SCENARIOS = ("jump", "gap", "clean", "detour", "traffic", "requested",
             "alternative", "corrected", "pending", "capped")
EXTRA_DISTANCE = {"detour", "requested", "alternative", "corrected", "capped"}


def rows(folder, name):
    with (folder / (name + ".jsonl")).open() as stream:
        yield from map(json.loads, stream)


def hashes(folder):
    return {str(p.relative_to(folder)): digest(p) for p in folder.rglob("*")
            if p.is_file() and p != folder / "manifest.json"}


def policy_for(policies, pickup):
    instant = datetime.fromisoformat(pickup)
    eligible = [p for p in policies if p["city"] == "NYC" and p["category"] == "fare"
                and datetime.fromisoformat(p["effective_from"]) <= instant
                < datetime.fromisoformat(p["effective_to"])]
    if len(eligible) != 1:
        raise DatasetError("missing or ambiguous fare policy")
    return eligible[0]["policy_id"]


def update_fare_policy(policy):
    # Retain clause 1 for the existing policy question set.
    policy["clauses"] = [
        f"Synthetic policy {policy['policy_id']} / {policy['effective_from']} to {policy['effective_to']} (exclusive)",
        "1. Deduct earlier corrections from a verified overcharge.",
        "2. Require settlement, at least 80% GPS coverage, no gaps over 60 s and no implausible jumps.",
        "3. Review delays above both 30% and 300 s. Refer uncertain evidence for review.",
        "4. For excess above both 20% and 1 km, use planned distance unless a rider change or",
        "dispatch alternative is verified. Otherwise use measured travel. Round to nearest 100 m.",
        "5. Apply the quoted fixed fee plus the rate per 100 m. Cap proposals at refundable funds.",
        "6. Independent human approval is required before any simulated refund.",
    ]


def route(trip, anchors, scenario, step):
    start = datetime.fromisoformat(trip["pickup_time"])
    seconds = int((datetime.fromisoformat(trip["dropoff_time"]) - start).total_seconds())
    offsets = [*range(0, seconds, step), seconds]
    # Geod uses longitude first. The synthetic point store uses named coordinates.
    a, b = [anchors[trip[key]][::-1] for key in ("pickup_zone", "dropoff_zone")]
    angle, _, direct = EARTH.inv(*a, *b)
    baseline = direct or 1000  # A same-zone control goes 500 m out and back.
    distance = baseline
    if scenario in EXTRA_DISTANCE:
        distance += max(1500, baseline * .4)
    middle = EARTH.fwd(*a, angle, direct/2)[:2]
    height = math.sqrt(max(0, distance**2 - direct**2))/2
    bend = EARTH.fwd(*middle, angle+90, height)[:2]
    pause = max(320, seconds//3) if scenario == "traffic" else 0
    if seconds <= pause or len(offsets) < 8:
        raise DatasetError("trip too short for route simulation")
    pivot = len(offsets)//2
    points = []
    for i, offset in enumerate(offsets):
        # Keep the planned sample count even when observations are missing.
        if scenario == "gap" and pivot <= i < pivot + math.ceil(60/step):
            continue
        if i <= pivot:
            origin, end = a, bend
            fraction = offset/offsets[pivot]
        else:
            origin, end = bend, b
            fraction = max(0, (offset-offsets[pivot]-pause)/(seconds-offsets[pivot]-pause))
        bearing, _, length = EARTH.inv(*origin, *end)
        lon, lat, _ = EARTH.fwd(*origin, bearing, length*fraction)
        if scenario == "jump" and i == pivot:
            lat += .25
        points.append(dict(trip_id=trip["trip_id"], sequence=i, lat=round(lat, 7),
                           lon=round(lon, 7), occurred_at=(start+timedelta(seconds=offset)).isoformat()))
    points[1], points[2] = points[2], points[1]  # Replay must use event time.
    plan = dict(trip_id=trip["trip_id"], interval_seconds=step, expected=len(offsets),
                planned_metres=round(baseline), planned_seconds=seconds-pause)
    if scenario in ("requested", "alternative"):
        plan["verified_change"] = dict(source="rider" if scenario == "requested" else "dispatch",
                                       occurred_at=trip["pickup_time"], distance_metres=round(distance))
    return plan, points, round(distance)


def money(cents):
    return f"{Decimal(cents)/100:.2f}"


def bill(trip, scenario, planned, travelled, policy):
    # Split the existing TLC fare proxy into synthetic metered and fixed charges.
    ref = trip["trip_id"]
    total = int(Decimal(trip["final_fare"])*100)
    units = (travelled+50)//100
    rate = min(10, total//(2*units))
    if rate < 1:
        raise DatasetError("insufficient fare for synthetic tariff")
    fare = dict(trip_id=ref, currency="USD", city="NYC", policy_id=policy,
                fixed_cents=total-units*rate, cents_per_100m=rate, billed_units=units)
    excess = (units-(planned+50)//100)*rate
    credit = excess//2 if scenario == "corrected" else 0
    available = excess//2 if scenario == "capped" else total-credit
    end = datetime.fromisoformat(trip["dropoff_time"])
    events = [dict(event_id="EV-"+ref, payment_id="P-"+ref, obligation="O-"+ref, trip_id=ref,
                   currency="USD", occurred_at=end.isoformat(), amount=money(total),
                   status="pending" if scenario == "pending" else "settled",
                   refundable_cents=0 if scenario == "pending" else available)]
    if credit:
        events.append(dict(events[0], event_id="CR-"+ref, status="correction", amount=money(credit),
                           occurred_at=(end+timedelta(minutes=1)).isoformat()))
    # Generate the offline oracle from the simulated event, never from a v3 label.
    decision, amount = "no_refund", None
    if scenario in ("jump", "gap", "traffic", "pending"):
        decision = "needs_review"
    elif scenario in ("detour", "corrected", "capped"):
        decision, amount = "refund", money(min(excess-credit, available))
    return fare, events, dict(scenario=scenario, gt_decision=decision, amount=amount)


def enrich_split(folder, policies, anchors, seed):
    held = folder.name == "holdout"
    plans = [] if held else list(rows(folder, "traces"))
    # Reuse the 50 test IDs and expand the development controls from four to ten.
    ids = [r["trip_id"] for r in (rows(folder, "disputes") if held else plans[:10])]
    scenarios = list(SCENARIOS) * (5 if held else 1)
    trips = {t["trip_id"]: t for t in rows(folder, "trips") if t["trip_id"] in ids}
    if held:
        rng = random.Random(seed)
        rng.shuffle(scenarios)
        # Leave room for a stationary period on the delay examples.
        for i, ref in enumerate(ids):
            if scenarios[i] == "traffic" and trips[ref]["trip_time"] < 800:
                j = next(j for j, k in enumerate(ids)
                         if trips[k]["trip_time"] >= 800 and scenarios[j] != "traffic")
                scenarios[i], scenarios[j] = scenarios[j], scenarios[i]
    cases, fares, answers, gps = [], [], [], []
    payments = [] if held else list(rows(folder, "payments"))
    points = [] if held else [r for r in rows(folder, "points") if r["trip_id"] not in trips]
    plans = plans[len(ids):]
    for i, (ref, scenario) in enumerate(zip(ids, scenarios, strict=True)):
        trip = trips[ref]
        policy = policy_for(policies, trip["pickup_time"])
        step = 4 if (not held and i < 4) or (held and i == scenarios.index("jump")) else 20
        plan, samples, metres = route(trip, anchors, scenario, step)
        fare, events, answer = bill(trip, scenario, plan["planned_metres"], metres, policy)
        case_id = "C-F-"+ref
        cases.append(dict(case_id=case_id, trip_id=ref, type="fare_dispute", assigned_to="OP-01",
                          access_label="support", evidence_version=trip["evidence_version"],
                          description="Please review my route and fare."))
        answers.append(dict(answer, case_id=case_id))
        gps.append(dict(trip_id=ref, anomaly=scenario if scenario in ("jump", "gap") else "clean"))
        plans.append(plan)
        points.extend(samples)
        fares.append(fare)
        payments.extend(events)
    for name, records in dict(disputes=cases, fares=fares, payments=payments,
                              points=points, traces=plans).items():
        write_rows(folder / (name+".jsonl"), records)
    return answers, gps


def enrich(output, *, source):
    # Temporary replay destinations are allowed outside the frozen tree.
    nested = output != NYC_EXPORT and output.resolve().is_relative_to(NYC_EXPORT.resolve())
    if output.exists() or output.is_symlink() or nested:
        raise DatasetError("destination exists or is inside a frozen dataset")
    manifest = source / "manifest.json"
    if digest(manifest) != PARENT:
        raise DatasetError("unexpected parent manifest")
    meta = json.loads(manifest.read_text())
    if hashes(source) != meta["hashes"]:
        raise DatasetError("parent files changed")
    _, anchors = verified_zones(meta)
    # Build in a private sibling and publish only after all checks succeed.
    with tempfile.TemporaryDirectory(dir=output.parent) as temp:
        work = shutil.copytree(source, Path(temp) / "v4")
        dev, held, labels = (work / name for name in ("development", "holdout", "evaluation"))
        policies = list(rows(dev, "policies"))
        for policy in policies:
            if policy["category"] == "fare" and policy["city"] == "NYC":
                update_fare_policy(policy)
        write_rows(dev / "policies.jsonl", policies)
        controls, gps = enrich_split(dev, policies, anchors, meta["seed"])
        answers, held_gps = enrich_split(held, policies, anchors, meta["seed"])
        write_rows(labels / "development_disputes.jsonl", controls)
        write_rows(labels / "disputes.jsonl", answers)
        write_rows(labels / "gps.jsonl", gps + held_gps)
        counts = Counter()
        for folder in (dev, held):
            for path in folder.glob("*.jsonl"):
                counts[path.stem] += sum(1 for _ in rows(folder, path.stem))
        if abs(counts.total()-110000) > 5500:
            raise DatasetError("extended record budget exceeded")
        intervals = Counter(str(r["interval_seconds"]) for f in (dev, held) for r in rows(f, "traces"))
        meta.update(dataset_version="v4", schema="v4", parent_sha256=PARENT, counts=counts,
                    total=counts.total(), variance=counts.total()-110000, intervals=intervals,
                    hashes=hashes(work))
        meta["synthetic"].extend(["planned routes and verified changes", "NYC fare components and payment limits"])
        (work / "manifest.json").write_text(json.dumps(meta, sort_keys=True, indent=2)+"\n")
        if digest(work / "manifest.json") != COMBINED_PIN:
            raise DatasetError("rebuilt v4 does not match the pinned manifest")
        work.chmod(0o700)
        work.rename(output)
    return meta


def export_tlc_trips(source, output):
    """Export only values derived from NYC TLC, with no scenario or ticket records."""
    if not needs_export(output):
        raise DatasetError("TLC export already exists")
    fields = ("trip_id", "request_time", "pickup_time", "dropoff_time", "pickup_zone", "dropoff_zone",
              "trip_miles", "trip_time", "provenance")
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as temp:
        stage = Path(temp) / "generated"
        stage.mkdir(mode=0o700)
        for split in ("development", "holdout"):
            folder = stage / split
            folder.mkdir(parents=True, mode=0o700)
            # The sample's final fare field is the TLC base passenger fare in USD.
            write_rows(folder / "trips.jsonl", (
                {**{field: row[field] for field in fields}, "base_passenger_fare_usd": row["final_fare"]}
                for row in rows(source / split, "trips") if row["provenance"].startswith("fhvhv_tripdata_")
            ))
        shutil.copyfile(source / "development/zones.jsonl", stage / "zones.jsonl")
        stage.rename(output)


def read_manifest(path):
    manifest = path / "manifest.json"
    if digest(manifest) != PIN:
        raise DatasetError("unexpected v4 manifest")
    return json.loads(manifest.read_text())


def checked_file(root, fingerprints, name):
    path = root / name
    if path.is_symlink() or digest(path) != fingerprints[name]:
        raise DatasetError("v4 file does not match its manifest")
    return path


def needs_export(path):
    if path.is_symlink():
        raise DatasetError("dataset destinations must not be symbolic links")
    return not path.exists() or (path.is_dir() and not any(path.iterdir()))


def separate_exports(scenarios, trips, support):
    """Separate a verified, temporary combined build before publishing any data."""
    manifest = scenarios / "manifest.json"
    if digest(manifest) != COMBINED_PIN:
        raise DatasetError("unexpected combined v4 manifest")
    meta = json.loads(manifest.read_text())
    if hashes(scenarios) != meta["hashes"]:
        raise DatasetError("combined v4 files changed")

    export_tlc_trips(scenarios, trips)
    dev = scenarios / "development"
    write_rows(dev / "bengaluru_trips.jsonl", (row for row in rows(dev, "trips") if row["currency"] == "INR"))
    for path in (dev / "trips.jsonl", dev / "zones.jsonl", scenarios / "holdout/trips.jsonl"):
        path.unlink()

    # Keep adapted text with Bitext. Store cross-source links with the synthetic scenarios.
    support.mkdir(mode=0o700)
    text_fields = {"ticket_id", "text", "channel", "bitext_row"}
    write_rows(support / "tickets.jsonl", ({k: v for k, v in row.items() if k in text_fields}
                                           for row in rows(dev, "tickets")))
    write_rows(dev / "ticket_links.jsonl", ({k: v for k, v in row.items()
                                            if k == "ticket_id" or k not in text_fields}
                                           for row in rows(dev, "tickets")))
    (dev / "tickets.jsonl").unlink()
    meta.update(hashes=hashes(scenarios), tlc_hashes=hashes(trips), support_hashes=hashes(support))
    manifest.write_text(json.dumps(meta, sort_keys=True, indent=2) + "\n")


def prepare_exports(path, support_export=SUPPORT_EXPORT):
    exports = (path, support_export)
    missing = [needs_export(root) for root in exports]
    if any(missing):
        path.parent.mkdir(parents=True, exist_ok=True)
        # Rebuild privately and check all existing exports before publishing a missing one.
        with tempfile.TemporaryDirectory(dir=path.parent) as temp:
            parent, scenarios, trips, support = (Path(temp) / name for name in ("sampled", "scenarios", "trips", "support"))
            build_sampled_inputs(TRIP_RAW, parent, 20261212)
            enrich(scenarios, source=parent)
            separate_exports(scenarios, trips, support)
            meta = read_manifest(scenarios)
            # TLC and scenario files share a directory but retain separate manifest inventories.
            shutil.copytree(trips, scenarios, dirs_exist_ok=True)
            expected = (meta["hashes"] | meta["tlc_hashes"], meta["support_hashes"])
            for root, fingerprints, absent in zip(exports, expected, missing, strict=True):
                if not absent and hashes(root) != fingerprints:
                    raise DatasetError("an existing export does not match v4")
            for root, staged, absent in zip(exports, (scenarios, support), missing, strict=True):
                if absent:
                    root.parent.mkdir(parents=True, exist_ok=True)
                    staged.rename(root)
    return read_manifest(path)


def dataset_rows(path, meta, split, name, *, support_export=SUPPORT_EXPORT):
    """Resolve the canonical data and restore the original importer records on read."""
    if name == "zones":
        source = checked_file(path, meta["tlc_hashes"], "zones.jsonl")
        yield from rows(source.parent, "zones")
    elif name == "trips":
        source = checked_file(path, meta["tlc_hashes"], f"{split}/trips.jsonl")
        for row in rows(source.parent, "trips"):
            fare = row.pop("base_passenger_fare_usd")
            ref = row["trip_id"].removeprefix("T-NY-")
            estimate = (Decimal(fare) * Decimal("0.95")).quantize(Decimal(".01"))
            yield dict(row, currency="USD", rider_id=f"R-NY-{ref}", driver_id=f"D-NY-{ref}",
                       final_fare=fare, estimated_fare=str(estimate), evidence_version="v1")
        if split == "development":
            checked_file(path, meta["hashes"], "development/bengaluru_trips.jsonl")
            yield from rows(path / split, "bengaluru_trips")
    elif name == "tickets":
        checked_file(support_export, meta["support_hashes"], "tickets.jsonl")
        checked_file(path, meta["hashes"], f"{split}/ticket_links.jsonl")
        for text, links in zip(rows(support_export, "tickets"), rows(path / split, "ticket_links"), strict=True):
            if text["ticket_id"] != links["ticket_id"]:
                raise DatasetError("ticket and scenario references do not match")
            yield {**text, **links}
    else:
        checked_file(path, meta["hashes"], f"{split}/{name}.jsonl")
        yield from rows(path / split, name)


def csv_trips(stream):
    """CSV numbers arrive as strings. Money stays decimal text."""
    for row in csv.DictReader(stream):
        try:
            row["trip_time"] = float(row["trip_time"])
            row["trip_miles"] = float(row["trip_miles"])
            yield row
        except (TypeError, ValueError, KeyError):
            yield None


def import_v4(engine, path=NYC_EXPORT, *, support_export=SUPPORT_EXPORT):
    meta = read_manifest(path)

    def records(source):
        return dataset_rows(path, meta, "development", source, support_export=support_export)

    # Use the same public zone inputs as v4. No held-out trip file is opened.
    lookup, anchors = verified_zones(meta)
    if lookup != list(records("zones")):
        raise ValueError("Zone lookup mismatch")
    with Session(engine) as db, db.begin():
        anchors.update(seed_geography(db))
    importer = Importer(engine, anchors)
    # Resolve only safety links first, before any ordinary batch processing.
    forms = list(records("safety"))
    needed = {row.get("trip_id") for row in forms}
    for raw in records("trips"):
        if raw["trip_id"] in needed:
            _, trip, _ = importer.validate("trips", raw)
            importer.trips[trip.trip_id] = trip
    counts = {"safety": importer.ingest("safety", forms)}
    importer.trips.clear()
    counts["zones"] = importer.ingest("zones", lookup)
    # The frozen JSONL sample already has typed numbers. Stream it directly.
    counts["trips"] = importer.ingest("trips", records("trips"))
    for source in ("policies", "traces", "points", "alerts", "tickets",
                   "payments", "fares", "disputes"):
        counts[source] = importer.ingest(source, records(source))
    return {"sources": counts, "published": drain(engine)}


def main(argv=None, *, path=NYC_EXPORT, support_export=SUPPORT_EXPORT):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build-only", action="store_true", help="Prepare the exports without opening SQLite.")
    args = parser.parse_args(argv)
    try:
        meta = prepare_exports(path, support_export)
        if args.build_only:
            print(json.dumps({"version": meta["dataset_version"], "records": meta["total"]}, sort_keys=True))
            return 0
        engine = open_database()
        try:
            result = import_v4(engine, path, support_export=support_export)
        finally:
            engine.dispose()
    except DatasetError as error:
        parser.exit(1, f"Dataset preparation or import stopped: {error}\n")
    except Exception:
        parser.exit(1, "Dataset preparation or import stopped. Check raw inputs, storage and demo setup.\n")
    print(json.dumps(result, sort_keys=True))
    return int(any(row["rejected"] for row in result["sources"].values()))


if __name__ == "__main__":
    raise SystemExit(main())
