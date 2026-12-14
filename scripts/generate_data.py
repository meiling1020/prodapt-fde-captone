"""Build local, deterministic RideDesk inputs. Never send raw rows to stdout."""

import argparse
import csv
import hashlib
import json
import math
import random
import re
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
from PIL import Image, ImageDraw, ImageFont
from pyproj import Transformer
from reportlab.pdfgen.canvas import Canvas

from app.contracts import TicketRecord, Trip

# Resolve the data folder from this script, even when run from another directory.
DATA_DIR = Path(__file__).resolve().parents[1] / "data"
NY = ZoneInfo("America/New_York")
START = datetime(2026, 12, 12, 12, 30, tzinfo=timezone.utc)
COLUMNS = ["request_datetime", "pickup_datetime", "dropoff_datetime", "PULocationID",
           "DOLocationID", "base_passenger_fare", "trip_time", "trip_miles"]
TARGET = 100_000
DEV_MONTHS = ("2025-10", "2026-01", "2026-04", "2026-07")
TEST_MONTH = "2026-10"
PER_MONTH = 10_000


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


def sources(raw, version="v1"):
    if version not in ("v1", "v2", "v3"):
        raise DatasetError("unsupported dataset version")
    paths = {}
    trips = {"trips": "nyc_tlc/fhvhv_tripdata_2026-01.parquet"}
    if version in ("v2", "v3"):
        trips = {month: f"nyc_tlc/fhvhv_tripdata_{month}.parquet"
                 for month in (*DEV_MONTHS, TEST_MONTH)}
    for name, pattern in {
        **trips,
        "zones": "nyc_tlc/taxi_zone_lookup.csv", "bitext": "bitext/Bitext*.csv",
        **{ext: f"nyc_tlc/taxi_zones/taxi_zones.{ext}" for ext in ("shp", "shx", "dbf", "prj")},
    }.items():
        found = sorted(raw.glob(pattern))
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


def licences(folder, labels, rng, held):
    # Keep both versions of a driver's document in the same split.
    issues = ["valid", "changed", "expired", "unreadable", "valid"] * 10
    rng.shuffle(issues)
    if not held:
        issues[0] = "changed"
    answers, docs = [], []
    for i, issue in enumerate(issues):
        number = (65000 if held else 55120) + i
        for revision in ("prior", "current"):
            current = revision == "current"
            code = f"DEMO-{number}" + ("B" if current and issue == "changed" else "A")
            expiry = "2025-12-31" if current and issue == "expired" else "2028-12-31"
            image = Image.new("RGB", (800, 320), "white")
            draw = ImageDraw.Draw(image)
            font = ImageFont.load_default(size=36)
            draw.text((30, 24), "SYNTHETIC LICENCE / VOID", font=font, fill="black")
            if not (current and issue == "unreadable"):
                draw.text((30, 106), f"Licence {code}", font=font, fill="black")
                draw.text((30, 185), f"Expiry {expiry}", font=font, fill="black")
            name = f"D-{number}-{revision}.png"
            image.save(folder / name)
            docs.append(dict(driver_id=f"D-{number}", version=revision, file=name))
            if held and current:
                answers.append(dict(file=name, issue=issue))
    write_rows(folder / "documents.jsonl", docs)
    if held:
        write_rows(labels / "documents.jsonl", answers)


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
                pdf = Canvas(str(dev / f"{key}.pdf"), invariant=1)
                pdf.drawString(50, 780, f"Synthetic policy {key} / {year}")
                pdf.drawString(50, 740, "1. " + clause)
                pdf.save()
                docs.append(dict(policy_id=key, file=key+".pdf", city=city, category=topic,
                                 version=version, effective_from=f"{year}-01-01T00:00:00Z",
                                 effective_to=f"{year+1}-01-01T00:00:00Z"))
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


def temporal_split(files, anchors, seed, *, stratified=False):
    training, stats = [], {}
    # Each month gets an independent random stream. Filtering the test month
    # cannot affect which trips or linked records are selected for development.
    for month in (*DEV_MONTHS, TEST_MONTH):
        trips, stats[month] = sample_trips(files[month], anchors, random.Random(f"{seed}:{month}"),
                                           PER_MONTH, month=month, stratified=stratified)
        if month == TEST_MONTH:
            evaluation = trips
        else:
            training.extend(trips)
    # Mix development months before selecting GPS traces, incidents and tickets.
    random.Random(f"{seed}:development").shuffle(training)
    return training, evaluation, stats


def build(raw, output, seed, version="v1"):
    files = sources(raw, version)
    rng = random.Random(seed)
    lookup, anchors = zones(files)
    if len(lookup) != 265:
        raise DatasetError("expected 265 TLC lookup entries")
    if version in ("v2", "v3"):
        training, evaluation, sampling = temporal_split(files, anchors, seed, stratified=version == "v3")
        # The additional test trips have a separate budget from development GPS.
        target = TARGET + PER_MONTH
    else:
        nyc, sampling = sample_trips(files["trips"], anchors, rng, 40_000)
        training, evaluation = nyc[:-150], nyc[-150:]
        target = TARGET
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
    licences(dev, labels, rng, False)
    licences(held, labels, rng, True)
    policies(dev, held, labels, rng)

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
    plans, points = traces(selected, target - counts.total() - len(selected))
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
        sources={str(path.relative_to(raw)): digest(path) for path in files.values()},
        attribution=["NYC TLC HVFHV January 2026 and taxi zones",
                     "Adapted Bitext customer support dataset v11 / CDLA-Sharing-1.0"],
        synthetic=["party IDs", "estimated fares", "zone anchors", "GPS", "Bengaluru",
                   "incidents", "payments", "safety", "licences", "policies", "privacy probes"],
        holdout=dict(disputes=50, safety=100, documents=50, answerable=50, unsupported=20),
        hashes={str(p.relative_to(output)): digest(p) for p in sorted(output.rglob("*")) if p.is_file()},
    )
    if version in ("v2", "v3"):
        manifest["dataset_version"] = version
        manifest["attribution"][0] = "NYC TLC HVFHV monthly files and taxi zones"
        manifest["temporal_split"] = dict(
            development_months=DEV_MONTHS, holdout_month=TEST_MONTH, trips_per_month=PER_MONTH,
            time_basis="pickup_time in America/New_York", target_records=target,
            excluded_from_split="Synthetic Bengaluru fixtures")
    if version == "v3":
        manifest["stratification"] = STRATA
    (output / "manifest.json").write_text(json.dumps(manifest, sort_keys=True, indent=2)+"\n")
    return manifest


def generate(raw, output, seed, *, version="v1"):
    # Never replace a frozen split or publish a partial dataset after a failed run.
    if output.exists():
        raise DatasetError("destination already exists")
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        stage = Path(tmp) / "dataset"
        stage.mkdir(mode=0o700)
        result = build(raw, stage, seed, version)
        stage.rename(output)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=20261212)
    parser.add_argument("--version", choices=("v1", "v2", "v3"), default="v1")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    try:
        output = args.output or DATA_DIR / "generated" / args.version
        report = generate(DATA_DIR / "raw", output, args.seed, version=args.version)
    except (ValueError, OSError, KeyError, TypeError, csv.Error, shapefile.ShapefileException) as error:
        # Avoid echoing source records or validation payloads on failure.
        message = str(error) if isinstance(error, DatasetError) else "invalid source data"
        parser.exit(1, message+"\n")
    # V3 has 360 quota rows. Keep those in the manifest and the CLI concise.
    keys = ["counts", "total", "sampling", "intervals"]
    if args.version == "v3":
        keys.remove("sampling")
    print(json.dumps({k: report[k] for k in keys}))
    print("manifest_sha256", digest(output / "manifest.json"))
