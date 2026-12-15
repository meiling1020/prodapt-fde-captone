"""Build the one-month Ride-Hailing Operations Dataset for the capstone assignment."""

import argparse
import csv
import json
import math
import random
import re
from collections import Counter, defaultdict
from datetime import timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from textwrap import wrap

from PIL import Image, ImageDraw, ImageFilter, ImageFont
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

from app.database import open_database
from app.tools.licence_documents import (
    SAMPLE_SIZE, SYNTHETIC_LICENCE_VERSION, LicenceDocument, preview as masked_licence,
)
from scripts.operations_data import (
    BITEXT_RAW, CONTEXTS, DATA_DIR, RISKS, SAFETY, SCENARIOS, STRATA, TARGET, TRIP_RAW, ZONE_FILES,
    DatasetError, bill, checked_file, digest, duration, hashes, import_development, policies, policy_for,
    route, rows, sample_trips, update_fare_policy, verified_zones, write_rows, zones,
)

OUTPUT = DATA_DIR / "generated/ride-hailing-operations"
MONTH = "2026-01"
SEED = 20261212
INCIDENTS = (
    ("payments", "timeout_retry", "payment_outage", "payment", "The payment timed out when I retried."),
    ("maps", "route_offset", "map_error", "route", "The app showed a different street from the one we took."),
    ("pricing", "multiplier_spike", "surge_bug", "fare_dispute", "The price jumped after I booked my ride."),
    ("location", "position_jump", "gps_spoofing_ring", "route", "The car marker jumped across the map."),
    ("fares", "tariff_mismatch", "fare_rule_error", "fare_dispute", "The charge looks wrong for this ride."),
)
INTENTS = {
    "fare_dispute": {"get_refund", "track_refund", "check_refund_policy", "check_cancellation_fee"},
    "payment": {"payment_issue", "check_payment_methods", "check_invoice", "get_invoice"},
    "route": {"track_order", "delivery_period", "change_order"},
    "lost_item": {"contact_customer_service", "contact_human_agent", "complaint"},
}


def support_examples(path, rng):
    pools = defaultdict(list)
    types = {intent: kind for kind, intents in INTENTS.items() for intent in intents}
    with path.open(encoding="utf-8-sig") as stream:
        for number, row in enumerate(csv.DictReader(stream), 1):
            if row["intent"] not in types:
                continue
            description = re.sub(r"\{\{[^}]+\}\}", "my trip", row["instruction"])
            description = re.sub(r"\b(order|parcel|package|purchase|delivery|shipment)\b",
                                 "ride", description, flags=re.I)
            pools[types[row["intent"]]].append((number, description))
    if any(not pools[kind] for kind in INTENTS):
        raise DatasetError("missing Bitext support intent")
    for pool in pools.values():
        rng.shuffle(pool)
    return pools


def incident_inputs(trips):
    # Align complaints with real sampled trip end times in the same half-hour.
    windows = defaultdict(list)
    local_windows = defaultdict(list)
    for trip in trips:
        end = trip.dropoff_time
        start = end.replace(minute=end.minute // 30 * 30, second=0, microsecond=0)
        windows[start].append(trip)
        local_windows[start, trip.pickup_zone].append(trip)
    alerts, contacts, answers, spoofing = [], [], [], []
    days = set()
    for i, (service, signal, cause, kind, description) in enumerate(INCIDENTS):
        candidates = (windows if i == 0 else local_windows).values()
        cohort = max((group for group in candidates
                      if group[0].dropoff_time.date() not in days
                      and (service != "location" or any(420 <= duration(t) <= 900 for t in group))),
                     key=len)
        end = cohort[0].dropoff_time
        days.add(end.date())
        start = end.replace(minute=end.minute // 30 * 30, second=0, microsecond=0)
        if service == "location":
            spoofing = [t for t in cohort if 420 <= duration(t) <= 900][:10]
            if not spoofing:
                raise DatasetError("no eligible traces for the location incident")
            cohort = spoofing
        members, cases = [], []
        for j in range(120):
            trip = cohort[j % len(cohort)]
            alert_id = f"A-OPS-{i}-{j:03}"
            event = dict(city="NYC", zone=trip.pickup_zone, service=service, error_family=signal)
            alerts.append(dict(event, event_id=alert_id, trip_id=trip.trip_id,
                               occurred_at=(start + timedelta(seconds=j * 10)).isoformat()))
            case_id = f"C-OPS-{i}-{j:03}"
            contacts.append((case_id, trip, kind, description, event))
            members.append(alert_id)
            cases.append(case_id)
        answers.append(dict(incident_id=f"I-OPS-{i}", root_cause=cause, alert_ids=members, case_ids=cases))
    return alerts, contacts, answers, spoofing


def case_record(case_id, trip, kind, description, events, pools, counters):
    pool = pools[kind]
    index = counters[kind]
    counters[kind] += 1
    source_row, example = pool[index % len(pool)]
    context = description or {
        "fare_dispute": "I have a question about the fare for my ride.",
        "payment": "I need help with the payment for my ride.",
        "route": "I need help with the route my driver used.",
        "lost_item": "I left an item in the car and need help.",
    }[kind]
    return dict(case_id=case_id, trip_id=trip.trip_id, type=kind, access_label="support",
                channel="chat" if index % 2 else "ticket", description=f"{context} {example}",
                bitext_row=source_row, occurred_at=trip.dropoff_time.isoformat(),
                **({"city": "NYC", "zone": trip.pickup_zone} | events))


def synthetic_parties(trips, split, rng, reference):
    rider_ids = [f"R-OPS-{split}-{i:04}" for i in range(2 * len(trips) // 20)]
    driver_ids = [f"D-OPS-{split}-{i:04}" for i in range(len(trips) // 20)]
    riders = [dict(rider_id=ref, city="NYC") for ref in rider_ids]
    drivers = [dict(driver_id=ref, city="NYC") for ref in driver_ids]
    # Assign every party to at least one trip, then simulate repeat usage.
    for i, trip in enumerate(trips):
        rider = rider_ids[i] if i < len(rider_ids) else rng.choice(rider_ids)
        driver = driver_ids[i] if i < len(driver_ids) else rng.choice(driver_ids)
        reference[trip.trip_id] = trip.model_copy(update={"rider_id": rider, "driver_id": driver})
    return riders, drivers


def trace_selection(groups, spoofing, rng):
    selected = {}
    for split, trips in groups.items():
        eligible = [t for t in trips if 420 <= duration(t) <= 900 and t.final_fare >= 10]
        rng.shuffle(eligible)
        anomalies = spoofing if split == "development" else []
        anomaly_ids = {t.trip_id for t in anomalies}
        other = [t for t in eligible if t.trip_id not in anomaly_ids]
        high = 10 if split == "development" else 50
        total = 1600 if split == "development" else 400
        if len(other) < total - len(anomalies):
            raise DatasetError("insufficient trips for GPS coverage")
        scenarios = list(SCENARIOS) * (high // len(SCENARIOS))
        rng.shuffle(scenarios)
        delayed = [t for t in other if duration(t) >= 800][:scenarios.count("traffic")]
        if len(delayed) != scenarios.count("traffic"):
            raise DatasetError("insufficient trips for delay scenarios")
        delayed_refs = {t.trip_id for t in delayed}
        ordinary = iter(t for t in other if t.trip_id not in delayed_refs)
        delays = iter(delayed)
        selected[split] = (
            [(next(delays if scenario == "traffic" else ordinary), scenario,
              scenario in ("jump", "gap", "detour"), True)
             for scenario in scenarios]
            + [(trip, "jump", True, False) for trip in anomalies]
            + [(next(ordinary), "clean", False, False) for _ in range(total - len(anomalies) - high)]
        )
    return selected


def write_trace_evidence(split, selected, reference, anchors, tariff_policies, interval):
    plans, points, fares, payments, answers, disputed = [], [], [], [], [], []
    for trip, scenario, high, with_fare in selected:
        record = reference[trip.trip_id].model_dump(mode="json")
        # Nearly coincident zone anchors need a usable simulated baseline.
        plan, observations, travelled = route(record, anchors, scenario, 4 if high else interval,
                                              minimum_anchor_distance=0.5)
        plans.append(plan)
        points.extend(observations)
        if with_fare:
            policy_id = policy_for(tariff_policies, record["pickup_time"])
            fare, events, answer = bill(record, scenario, plan["planned_metres"], travelled, policy_id)
            case_id = "C-FARE-" + trip.trip_id
            fares.append(fare)
            payments.extend(events)
            answers.append(dict(answer, case_id=case_id, trip_id=trip.trip_id))
            disputed.append((case_id, trip, "fare_dispute", "Please check my route and fare.", {}))
    for name, records in (("traces", plans), ("fares", fares), ("payments", payments)):
        write_rows(split / (name + ".jsonl"), records)
    write_rows(split / "restricted/points.jsonl", points)
    return disputed, answers


def write_safety(split, trips, count, rng):
    levels = list(SAFETY) * (count // len(SAFETY))
    rng.shuffle(levels)
    reports, expected = [], []
    for i, (severity, trip) in enumerate(zip(levels, trips)):
        case_id = "C-SAFE-" + trip.trip_id
        description = (f"{rng.choice(CONTEXTS)} {rng.choice(RISKS[severity])}"
                       if split.name == "holdout" else rng.choice(SAFETY[severity]))
        reports.append(dict(case_id=case_id, trip_id=None if i % 20 == 0 else trip.trip_id,
                            rider_id=trip.rider_id, type="safety", access_label="safety",
                            description=description, reported_at=trip.dropoff_time.isoformat()))
        expected.append(dict(case_id=case_id, severity=severity))
    write_rows(split / "restricted/safety.jsonl", reports)
    return expected


def licence_image(driver_number, identifier, issued, expiry, *, readable):
    """Draw the photographed RideDesk training card from the bundled sample layout."""
    canvas = Image.new("RGB", SAMPLE_SIZE, "#988b80")
    with Image.new("L", SAMPLE_SIZE) as shadow:
        ImageDraw.Draw(shadow).rounded_rectangle((177, 165, 1294, 837), radius=36, fill=175)
        canvas.paste("#3e302c", (0, 0), shadow.filter(ImageFilter.GaussianBlur(18)))
    draw = ImageDraw.Draw(canvas)
    title, caption, value = (ImageFont.load_default(size=size) for size in (43, 25, 46))
    purple, paper, ink = "#45374e", "#fbf8f0", "#152536"
    draw.rounded_rectangle((165, 146, 1274, 814), radius=33, fill=paper, outline=purple, width=5)
    draw.rounded_rectangle((180, 160, 1260, 268), radius=22, fill=purple)
    draw.text((208, 200), "RIDEDESK LAB  /  DRIVER LICENCE SAMPLE", fill="white", font=title,
              stroke_width=1, anchor="lm")
    draw.text((208, 242), "OCR TEST FIXTURE", fill="#eadfee", font=caption, anchor="lm")
    draw.ellipse((433, 238, 441, 246), fill="#eadfee")
    draw.text((461, 242), "FICTIONAL TRAINING ISSUER", fill="#eadfee", font=caption, anchor="lm")

    palettes = (("#e5dfea", "#c78f6f", "#58657b"), ("#d8e8e3", "#a36b4d", "#4c635a"),
                ("#e9dfd6", "#dcac87", "#6b5269"), ("#dce6ef", "#8e5744", "#465776"))
    panel, skin, shirt = palettes[driver_number % len(palettes)]
    draw.rounded_rectangle((208, 296, 484, 646), radius=19, fill=panel)
    draw.ellipse((232, 523, 461, 677), fill=shirt)
    draw.rectangle((323, 491, 370, 551), fill=skin)
    draw.ellipse((270, 334, 423, 516), fill="#302632")
    draw.ellipse((287, 374, 407, 518), fill=skin)
    draw.polygon(((286, 403), (293, 364), (367, 353), (399, 379)), fill="#302632")
    for x in (326, 372):
        draw.ellipse((x - 5, 420, x + 5, 430), fill="#302632")
    draw.arc((331, 447, 366, 481), 8, 172, fill="#644340", width=3)
    draw.rectangle((208, 596, 484, 646), fill="#eee9f1")
    draw.text((346, 620), "SYNTHETIC PORTRAIT", fill=purple, font=caption, anchor="mm")

    fields = (
        ("LICENCE ID", identifier if readable else ""),
        ("NAME", f"Driver Example {driver_number:03}"),
        ("ISSUED (YYYY-MM-DD)", issued),
        ("EXPIRES (YYYY-MM-DD)", expiry if readable else ""),
    )
    for i, (label, text) in enumerate(fields):
        y = 302 + i * 100
        draw.text((550, y), label, fill=purple, font=caption, anchor="lm")
        if text:
            draw.text((550, y + 45), text, fill=ink, font=value, stroke_width=1, anchor="lm")
        else:
            draw.rounded_rectangle((550, y + 30, 816, y + 60), radius=6, fill="#d7d0d6")
        draw.line((550, y + 76, 1217, y + 76), fill="#cfc1d0", width=2)

    draw.rounded_rectangle((182, 710, 1259, 796), radius=15, fill="#f3d382")
    draw.text((207, 753), "SAMPLE  /  NOT A VALID ID", fill="#332440", font=title, stroke_width=1, anchor="lm")
    return canvas


def write_licences(split, drivers, count, base):
    originals = split / "restricted/licences"
    previews = split / "licence-previews"
    originals.mkdir(mode=0o700)
    previews.mkdir(mode=0o700)
    records, labels = [], []
    # Two versions for each driver exercise comparison as well as expiry.
    for i, driver in enumerate(drivers[:count // 2]):
        driver_id = driver["driver_id"]
        driver_number = base + i
        for version in ("prior", "current"):
            outcome = ("consistent", "expired", "identifier_changed", "unreadable")[i % 4]
            prior = version == "prior"
            number = driver_number + (200 if not prior and outcome == "identifier_changed" else 0)
            if prior:
                issued, expiry = "2016-01-01", "2020-12-31"
            elif outcome == "expired":
                issued, expiry = "2021-01-01", "2025-12-31"
            else:
                issued, expiry = "2024-01-01", "2028-12-31"
            ref = f"LIC-{driver_id}-{version}"
            original = originals / f"{ref}.jpg"
            preview = previews / f"{ref}.png"
            with licence_image(driver_number, f"TEST-RD-{number:03}", issued, expiry,
                               readable=prior or outcome != "unreadable") as image:
                image.save(original, format="JPEG", quality=92, subsampling=0)
            document = LicenceDocument(original.read_bytes(), digest(original), SYNTHETIC_LICENCE_VERSION)
            preview.write_bytes(masked_licence(document))
            records.append(dict(document_id=ref, driver_id=driver_id, version=version, access_label="compliance",
                                evidence_version=SYNTHETIC_LICENCE_VERSION,
                                original=original.relative_to(split).as_posix(), preview=preview.relative_to(split).as_posix()))
            if version == "current":
                labels.append(dict(document_id=ref, previous_document_id=f"LIC-{driver_id}-prior",
                                   gt_decision=outcome))
    write_rows(split / "driver_documents.jsonl", records)
    return labels


def write_policy_pdf(path, clauses):
    writer = PdfWriter()
    page = writer.add_blank_page(width=612, height=792)
    page[NameObject("/Resources")] = DictionaryObject({
        NameObject("/Font"): DictionaryObject({NameObject("/F1"): DictionaryObject({
            NameObject("/Type"): NameObject("/Font"), NameObject("/Subtype"): NameObject("/Type1"),
            NameObject("/BaseFont"): NameObject("/Helvetica"),
        })}),
    })
    commands = ["BT /F1 10 Tf 14 TL 40 740 Td"]
    for clause in clauses:
        for line in wrap(clause, width=95):
            escaped = line.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
            commands.append(f"({escaped}) Tj T*")
    stream = DecodedStreamObject()
    stream.set_data((" ".join(commands) + " ET").encode("ascii"))
    page.replace_contents(stream)
    writer.write(path)


def write_reference(stage, rng, zone_catalogue):
    reference = stage / "reference"
    reference.mkdir(mode=0o700)
    write_rows(reference / "zones.jsonl", zone_catalogue)
    policies(reference, stage / "holdout", stage / "evaluation", rng)
    records = list(rows(reference, "policies"))
    for policy in records:
        if policy["city"] == "NYC" and policy["category"] == "fare":
            update_fare_policy(policy)
        write_policy_pdf(reference / policy["file"], policy["clauses"])
    write_rows(reference / "policies.jsonl", records)
    return records


def build(stage, trip_raw, support_raw, seed):
    source = trip_raw / f"fhvhv_tripdata_{MONTH}.parquet"
    geo = {key: trip_raw / filename for key, filename in ZONE_FILES.items()}
    support = sorted(support_raw.glob("Bitext*.csv"))
    if len(support) != 1 or any(not path.is_file() for path in [source, *geo.values()]):
        raise DatasetError("expected January HVFHV, the five TLC zone files and one Bitext CSV")
    catalogue, anchors = zones(geo)
    if len(catalogue) != 265:
        raise DatasetError("expected 265 TLC zones")
    rng = random.Random(seed)
    trips, sampling = sample_trips(source, anchors, rng, 40_000, month=MONTH, stratified=True)
    trips.sort(key=lambda trip: (trip.pickup_time, trip.trip_id))
    cutoff = trips[32_000].pickup_time
    groups = {"development": [trip for trip in trips if trip.pickup_time < cutoff],
              "holdout": [trip for trip in trips if trip.pickup_time >= cutoff]}
    for folder in ("development/restricted", "holdout/restricted", "evaluation"):
        (stage / folder).mkdir(parents=True, mode=0o700)
    tariff_policies = write_reference(stage, rng, catalogue)
    alerts, incident_cases, incident_answers, spoofing = incident_inputs(groups["development"])
    write_rows(stage / "development/alerts.jsonl", alerts)
    write_rows(stage / "evaluation/incidents.jsonl", incident_answers)
    selected = trace_selection(groups, spoofing, rng)
    # Reserve capacity for case-linked payments, questions and private fixtures.
    # Find the finest routine schedule that fits, counting endpoints before gaps.
    point_budget = 30_400
    interval = next((step for step in range(4, 61)
                     if sum(1 + math.ceil(duration(t) / (4 if hi else step))
                            for records in selected.values() for t, _, hi, _ in records) <= point_budget), None)
    if interval is None:
        raise DatasetError("cannot fit GPS schedules within the point budget")
    templates = support_examples(support[0], rng)
    reference = {}
    for i, (name, group) in enumerate(groups.items()):
        split = stage / name
        rng.shuffle(group)
        riders, drivers = synthetic_parties(group, name, rng, reference)
        write_rows(split / "riders.jsonl", riders)
        write_rows(split / "drivers.jsonl", drivers)
        write_rows(split / "restricted/trips.jsonl", (
            dict(reference[t.trip_id].model_dump(mode="json"), pickup_latlon=t.pickup_latlon,
                 dropoff_latlon=t.dropoff_latlon) for t in group
        ))
        fare_cases, fare_answers = write_trace_evidence(split, selected[name], reference, anchors, tariff_policies, interval)
        cases = fare_cases + (incident_cases if i == 0 else [])
        goals = 16_000 if i == 0 else 4_000
        for j, trip in enumerate(group[:goals - len(cases)]):
            cases.append((f"C-OPS-{name}-{j:05}", trip, rng.choice(list(INTENTS)), None, {}))
        pools = {kind: examples[len(examples) * 4 // 5:] if i else examples[:len(examples) * 4 // 5]
                 for kind, examples in templates.items()}
        offsets = Counter()
        write_rows(split / "tickets.jsonl", (case_record(*entry, pools, offsets) for entry in cases))
        licence_base = 100 + i * 400
        licence = f"TEST-RD-{licence_base:03}"
        licence_answers = write_licences(split, drivers, 160 if i == 0 else 40, licence_base)
        safety_answers = write_safety(split, [reference[t.trip_id] for t in group], 240 if i == 0 else 60, rng)
        for key, data in (("disputes", fare_answers), ("licences", licence_answers), ("safety", safety_answers)):
            write_rows(stage / "evaluation" / f"{name}-{key}.jsonl", data)
        # Exercise free text and structured fields with the same synthetic canaries.
        phone = f"+1-202-555-01{76 + i}"
        home = [round(39.123487 + i, 6), round(-71.654329 - i, 6)]
        case_id, trip, *_ = cases[len(fare_cases) + (len(incident_cases) if i == 0 else 0)]
        linked = reference[trip.trip_id]
        write_rows(split / "restricted/privacy_cases.jsonl", [
            dict(case_id=case_id, rider_id=linked.rider_id, driver_id=linked.driver_id,
                 access_label="support", phone=phone, home_latlon=home, licence_number=licence,
                 description=f"My fare was too high. Call {phone}. Saved home {home[0]}, {home[1]}. ID {licence}."),
        ])

    counts = {p.relative_to(stage).as_posix(): sum(1 for _ in rows(p.parent, p.stem))
              for p in sorted(stage.rglob("*.jsonl")) if p.parent.name != "evaluation"}
    total = sum(counts.values())
    if abs(total - TARGET) > TARGET * .05:
        raise DatasetError("record budget outside five percent tolerance")
    meta = dict(
        dataset_name="Ride-Hailing Operations Dataset (public base plus synthetic enrichment)",
        version="operations-v1", month=MONTH, seed=seed, target_records=TARGET,
        total=total, counts=counts, routine_interval_seconds=interval, investigation_interval_seconds=4,
        holdout_pickup_from=cutoff.isoformat(), sampling=sampling, stratification=STRATA,
        sources={f"nyc_tlc/{p.relative_to(trip_raw).as_posix()}": digest(p) for p in [source, *geo.values()]}
        | {f"bitext/{support[0].name}": digest(support[0])},
        attribution=["NYC TLC High Volume FHV January 2026 and taxi zones",
                     "Adapted Bitext customer support v11 (CDLA-Sharing-1.0)"],
        hashes=hashes(stage),
    )
    (stage / "manifest.json").write_text(json.dumps(meta, sort_keys=True, indent=2) + "\n")
    return meta


def import_operations(engine, output):
    meta = json.loads((output / "manifest.json").read_text())
    if meta.get("version") != "operations-v1":
        raise DatasetError("expected operations-v1 dataset")
    locations = {
        "zones": "reference/zones.jsonl", "policies": "reference/policies.jsonl",
        "trips": "development/restricted/trips.jsonl", "points": "development/restricted/points.jsonl",
        "safety": "development/restricted/safety.jsonl",
        **{name: f"development/{name}.jsonl"
           for name in ("traces", "alerts", "tickets", "payments", "fares")},
    }
    paths = {name: checked_file(output, meta["hashes"], relative) for name, relative in locations.items()}
    lookup, anchors = verified_zones(meta)
    fare_refs = {row["trip_id"] for row in rows(paths["fares"].parent, "fares")}

    def records(source):
        if source == "disputes":
            for row in rows(paths["tickets"].parent, "tickets"):
                if row["trip_id"] in fare_refs and row["case_id"] == "C-FARE-" + row["trip_id"]:
                    yield {key: row[key] for key in ("case_id", "trip_id", "type", "description", "access_label")} | {
                        "assigned_to": "OP-01", "evidence_version": "v1",
                    }
            return
        path = paths[source]
        for raw in rows(path.parent, path.stem):
            if source == "tickets":
                yield {
                    "ticket_id": raw["case_id"], "text": raw["description"], "city": raw.get("city", "NYC"),
                    "zone": raw["zone"], "service": raw.get("service", "support"),
                    "error_family": raw.get("error_family", "inquiry"),
                    **{key: raw[key] for key in ("channel", "bitext_row", "trip_id", "occurred_at")},
                }
            else:
                remove = {"trips": ("pickup_latlon", "dropoff_latlon"), "alerts": ("trip_id",),
                          "safety": ("access_label", "rider_id")}
                yield {key: value for key, value in raw.items() if key not in remove.get(source, ())}

    return import_development(engine, lookup, anchors, records)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    parser.add_argument("--seed", type=int, default=SEED)
    parser.add_argument("--import", dest="load", action="store_true",
                        help="Import an existing export's development records into SQLite.")
    args = parser.parse_args()
    output = args.output.resolve()
    if args.load:
        try:
            engine = open_database()
            try:
                result = import_operations(engine, output)
            finally:
                engine.dispose()
        except (OSError, KeyError, ValueError):
            parser.exit(1, "Dataset import stopped. Check the export, source zone files and SQLite setup.\n")
        print(json.dumps(result, sort_keys=True))
        return int(any(row["rejected"] for row in result["sources"].values()))
    if output.exists():
        parser.exit(1, "Destination already exists. Choose a new output directory.\n")
    output.parent.mkdir(parents=True, exist_ok=True)
    try:
        with TemporaryDirectory(dir=output.parent) as temp:
            stage = Path(temp) / "operations"
            stage.mkdir(mode=0o700)
            manifest = build(stage, TRIP_RAW, BITEXT_RAW, args.seed)
            stage.rename(output)
    except DatasetError as error:
        parser.exit(1, f"{error}\n")
    print(f"Built {manifest['total']:,} records in {output}")


if __name__ == "__main__":
    raise SystemExit(main())
