"""Public input sampling, synthetic evidence and development import for the capstone."""

import csv
import hashlib
import json
import math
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

from app.contracts import Trip
from app.services.evidence.geography import seed_geography
from app.services.operations.ingest import Importer, drain


# Resolve the data folder from this script, even when run from another directory.
DATA_DIR = Path(__file__).resolve().parents[1] / "data"
TRIP_RAW = DATA_DIR / "nyc_tlc/raw"
BITEXT_RAW = DATA_DIR / "customer_support/raw"
ZONE_FILES = {"zones": "taxi_zone_lookup.csv",
              **{ext: f"taxi_zones/taxi_zones.{ext}" for ext in ("shp", "shx", "dbf", "prj")}}
NY = ZoneInfo("America/New_York")
START = datetime(2026, 12, 12, 12, 30, tzinfo=timezone.utc)
COLUMNS = ["request_datetime", "pickup_datetime", "dropoff_datetime", "PULocationID",
           "DOLocationID", "base_passenger_fare", "trip_time", "trip_miles"]
TARGET = 100_000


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


def duration(trip):
    return int((trip.dropoff_time-trip.pickup_time).total_seconds())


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


def route(trip, anchors, scenario, step, *, minimum_anchor_distance=0):
    start = datetime.fromisoformat(trip["pickup_time"])
    seconds = int((datetime.fromisoformat(trip["dropoff_time"]) - start).total_seconds())
    offsets = [*range(0, seconds, step), seconds]
    # Geod uses longitude first. The synthetic point store uses named coordinates.
    a, b = [anchors[trip[key]][::-1] for key in ("pickup_zone", "dropoff_zone")]
    angle, _, direct = EARTH.inv(*a, *b)
    baseline = direct if direct > minimum_anchor_distance else 1000  # 500 m out and back.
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


def checked_file(root, fingerprints, name):
    path = root / name
    if path.is_symlink() or digest(path) != fingerprints[name]:
        raise DatasetError("dataset file does not match its manifest")
    return path


def csv_trips(stream):
    """CSV numbers arrive as strings. Money stays decimal text."""
    for row in csv.DictReader(stream):
        try:
            row["trip_time"] = float(row["trip_time"])
            row["trip_miles"] = float(row["trip_miles"])
            yield row
        except (TypeError, ValueError, KeyError):
            yield None


def import_development(engine, lookup, anchors, records):
    if lookup != list(records("zones")):
        raise ValueError("Zone lookup mismatch")
    with Session(engine) as db, db.begin():
        anchors.update(seed_geography(db))
    importer = Importer(engine, anchors, number_external_tickets=True)
    # Resolve safety links before any ordinary batch processing.
    forms = list(records("safety"))
    needed = {row.get("trip_id") for row in forms}
    for raw in records("trips"):
        if raw["trip_id"] in needed:
            _, trip, _ = importer.validate("trips", raw)
            importer.trips[trip.trip_id] = trip
    counts = {"safety": importer.ingest("safety", forms)}
    importer.trips.clear()
    counts["zones"] = importer.ingest("zones", lookup)
    # JSONL records already contain typed numbers. Stream them directly.
    counts["trips"] = importer.ingest("trips", records("trips"))
    for source in ("policies", "traces", "points", "alerts", "tickets",
                   "payments", "fares", "disputes"):
        counts[source] = importer.ingest(source, records(source))
    return {"sources": counts, "published": drain(engine)}
