"""Explicit acceptance checks for the local one-month assignment export."""

import json
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from decimal import Decimal

import pytest
from PIL import Image
from pypdf import PdfReader
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.support import analyse_dispute
from app.contracts import Trip
from app.database import open_database
from app.models import SourceEvent
from app.security.privacy import protected_payload
from app.services.evidence.fares import balance, calculate, tariff
from app.services.evidence.routes import reconstruct as measure_route
from app.services.operations.incidents import correlate
from app.tools.licence_documents import (
    SAMPLE_SIZE, SYNTHETIC_LICENCE_VERSION, LicenceDocument, ocr_input,
)
from scripts.datasets.build_operations_dataset import MONTH, OUTPUT
from scripts.datasets.import_operations_dataset import import_operations
from scripts.datasets.operations_data import BITEXT_RAW, NY, TRIP_RAW, digest, hashes, rows


@pytest.fixture(scope="module")
def manifest():
    return json.loads((OUTPUT / "manifest.json").read_text())


def test_source_and_record_reconciliation(manifest):
    assert hashes(OUTPUT) == manifest["hashes"]
    counts = {p.relative_to(OUTPUT).as_posix(): sum(1 for _ in rows(p.parent, p.stem))
              for p in OUTPUT.rglob("*.jsonl") if p.parent.name != "evaluation"}
    assert counts == manifest["counts"]
    assert sum(counts.values()) == manifest["total"]
    assert abs(manifest["total"] - 100_000) <= 5000
    assert sum(n for path, n in counts.items() if path.endswith("/trips.jsonl")) == 40_000
    assert counts["reference/zones.jsonl"] == 265
    assert counts["reference/policies.jsonl"] == 20
    assert sum(n for path, n in counts.items() if path.endswith("/tickets.jsonl")) == 20_000
    assert sum(n for path, n in counts.items() if path.endswith("/safety.jsonl")) == 300
    assert sum(n for path, n in counts.items() if path.endswith("/driver_documents.jsonl")) == 200
    development_text = {r["bitext_row"] for r in rows(OUTPUT / "development", "tickets")}
    holdout_text = {r["bitext_row"] for r in rows(OUTPUT / "holdout", "tickets")}
    assert development_text.isdisjoint(holdout_text)
    for name, expected in manifest["sources"].items():
        folder, relative = name.split("/", 1)
        assert digest((TRIP_RAW if folder == "nyc_tlc" else BITEXT_RAW) / relative) == expected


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



@pytest.mark.parametrize("split, trace_count, dispute_count", [("development", 1600, 10), ("holdout", 400, 50)])
def test_linked_records(split, trace_count, dispute_count, manifest):
    folder = OUTPUT / split
    private = folder / "restricted"
    cutoff = datetime.fromisoformat(manifest["holdout_pickup_from"])
    trips = {r["trip_id"]: r for r in rows(private, "trips")}
    tickets = {r["case_id"]: r for r in rows(folder, "tickets")}
    riders = {r["rider_id"] for r in rows(folder, "riders")}
    drivers = {r["driver_id"] for r in rows(folder, "drivers")}
    zones = {r["LocationID"] for r in rows(OUTPUT / "reference", "zones")}
    assert len(trips) == manifest["counts"][f"{split}/restricted/trips.jsonl"]
    assert len(tickets) == manifest["counts"][f"{split}/tickets.jsonl"]
    trip_refs = set()
    for row in trips.values():
        trip = Trip.model_validate(row)
        assert (trip.pickup_time < cutoff) == (split == "development")
        assert trip.pickup_time.astimezone(NY).strftime("%Y-%m") == MONTH
        assert trip.provenance.startswith(f"fhvhv_tripdata_{MONTH}.parquet#row=")
        trip_refs.add(trip.provenance)
        assert trip.rider_id in riders and trip.driver_id in drivers
        assert {trip.pickup_zone, trip.dropoff_zone} <= zones
    assert len(trip_refs) == len(trips)
    assert all(r["trip_id"] in trips and r["access_label"] == "support" and r["bitext_row"] > 0
               for r in tickets.values())
    safety = {r["case_id"]: r for r in rows(private, "safety")}
    assert set(safety).isdisjoint(tickets)
    assert all(r["rider_id"] in riders and (r["trip_id"] is None or r["trip_id"] in trips)
               and r["access_label"] == "safety" for r in safety.values())
    assert any(r["trip_id"] is None for r in safety.values())
    safety_labels = list(rows(OUTPUT / "evaluation", f"{split}-safety"))
    assert set(safety) == {r["case_id"] for r in safety_labels}
    assert set(Counter(r["severity"] for r in safety_labels)) == {"S1", "S2", "S3", "S4"}

    plans = {r["trip_id"]: r for r in rows(folder, "traces")}
    points = defaultdict(list)
    for point in rows(private, "points"):
        points[point["trip_id"]].append(point)
    assert len(plans) == trace_count and set(plans) == set(points) <= trips.keys()
    assert {p["interval_seconds"] for p in plans.values()} == {4, manifest["routine_interval_seconds"]}
    for ref, plan in plans.items():
        start, end = (datetime.fromisoformat(trips[ref][key]) for key in ("pickup_time", "dropoff_time"))
        seen = set()
        for point in points[ref]:
            seq = point["sequence"]
            assert seq not in seen and 0 <= seq < plan["expected"]
            seen.add(seq)
            assert datetime.fromisoformat(point["occurred_at"]) == min(
                end, start + timedelta(seconds=seq * plan["interval_seconds"]))
        assert {0, plan["expected"] - 1} <= seen
    fares = {r["trip_id"]: r for r in rows(folder, "fares")}
    policies = {r["policy_id"]: r for r in rows(OUTPUT / "reference", "policies")}
    payments = defaultdict(list)
    for row in rows(folder, "payments"):
        payments[row["trip_id"]].append(row)
    predictions = {}
    application = {}
    for ticket in tickets.values():
        ref = ticket["trip_id"]
        if ticket["case_id"] == "C-FARE-" + ref:
            case = ticket["case_id"]
            trip, meter, ledger = trips[ref], fares[ref], payments[ref]
            predictions[case] = reconstruct(trip, plans[ref], points[ref], meter, ledger)
            route = measure_route(trip, plans[ref], points[ref])
            sale = balance(ledger, trip["currency"])
            if route.issue or "settled" not in sale:
                application[case] = ("needs_review", None)
                continue
            policy = tariff(trip, meter, policies[meter["policy_id"]])
            result = analyse_dispute(case, calculate(ref, trip, route, policy, sale), trip_id=ref, policy=policy["policy"])
            decision = result["recommendation"]
            application[case] = (decision, result["amount"] if decision == "refund" else None)
    assert len(predictions) == dispute_count
    expected = {r["case_id"]: (r["gt_decision"], r["amount"])
                for r in rows(OUTPUT / "evaluation", f"{split}-disputes")}
    assert application == predictions == expected


def test_incident_membership_and_policy_pdfs():
    dev = OUTPUT / "development"
    alerts = {r["event_id"]: r for r in rows(dev, "alerts")}
    tickets = {r["case_id"]: r for r in rows(dev, "tickets")}
    labels = list(rows(OUTPUT / "evaluation", "incidents"))
    assert len(labels) == len({r["root_cause"] for r in labels}) == 5
    assert len(alerts) == 600
    for label in labels:
        events = [alerts[k] for k in label["alert_ids"]]
        contacts = [tickets[k] for k in label["case_ids"]]
        assert len(events) == len(contacts) == 120
        assert {(e["city"], e["zone"], e["service"], e["trip_id"]) for e in events} == {
            (t["city"], t["zone"], t["service"], t["trip_id"]) for t in contacts}
        times = [datetime.fromisoformat(r["occurred_at"]) for r in [*events, *contacts]]
        assert max(times) - min(times) < timedelta(minutes=30)
    for policy in rows(OUTPUT / "reference", "policies"):
        text = " ".join(PdfReader(OUTPUT / "reference" / policy["file"]).pages[0].extract_text().split())
        assert all(clause in text for clause in policy["clauses"])


@pytest.mark.parametrize("split", ["development", "holdout"])
def test_generated_canaries_pass_privacy_projections(split, caplog):
    folder = OUTPUT / split
    probe, = rows(folder / "restricted", "privacy_cases")
    markers = [probe["phone"], probe["licence_number"], *(str(n) for n in probe["home_latlon"])]
    assert all(marker in probe["description"] for marker in markers)
    for destination in ("model_input", "model_output", "embedding", "vector", "telemetry"):
        assert not any(marker in json.dumps(protected_payload(probe["description"], probe, destination=destination))
                       for marker in markers)
    release = list(folder.glob("*.jsonl"))
    assert sum(marker in path.read_text() for path in release for marker in markers) == 0
    assert not any(marker in caplog.text for marker in markers)


@pytest.mark.parametrize("split,count", [("development", 160), ("holdout", 40)])
def test_sample_style_licences_have_source_free_previews(split, count):
    folder = OUTPUT / split
    docs = list(rows(folder, "driver_documents"))
    assert len(docs) == len({d["document_id"] for d in docs}) == count
    previews = set()
    for doc in docs:
        assert doc["access_label"] == "compliance"
        assert doc["evidence_version"] == SYNTHETIC_LICENCE_VERSION
        original = folder / doc["original"]
        with Image.open(original) as source:
            assert (source.format, source.size, source.mode) == ("JPEG", SAMPLE_SIZE, "RGB")
        document = LicenceDocument(original.read_bytes(), digest(original), doc["evidence_version"])
        assert ocr_input(document).startswith(b"\x89PNG\r\n\x1a\n")
        preview = folder / doc["preview"]
        with Image.open(preview) as masked:
            assert (masked.format, masked.size, masked.mode) == ("PNG", SAMPLE_SIZE, "RGB")
            assert not masked.getexif()
        previews.add(digest(preview))
    # A different name, number, portrait, or date cannot alter the preview.
    assert len(previews) == 1


def test_import_and_replay(tmp_path, seed_database, manifest):
    engine = open_database(tmp_path / "operations.sqlite3")
    try:
        seed_database(engine)
        first = import_operations(engine, OUTPUT)
        rejections = {source: counts for source, counts in first["sources"].items() if counts["rejected"]}
        assert not rejections
        assert first["sources"]["trips"]["accepted"] == manifest["counts"]["development/restricted/trips.jsonl"]
        assert first["sources"]["tickets"]["accepted"] == 16_000
        assert first["sources"]["disputes"]["accepted"] == 10
        assert first["sources"]["safety"]["accepted"] == 240
        with Session(engine) as db, db.begin():
            held_trip = next(rows(OUTPUT / "holdout/restricted", "trips"))["trip_id"]
            assert db.scalar(select(SourceEvent).where(SourceEvent.trip_id == held_trip)) is None
            ranked = defaultdict(set)
            for incident in correlate(db):
                for zone in incident.zones:
                    ranked[incident.ranked_causes[0]["cause"]].update(zone.alerts)
            assert ranked == {label["root_cause"]: set(label["alert_ids"])
                              for label in rows(OUTPUT / "evaluation", "incidents")}
        replay = import_operations(engine, OUTPUT)
        assert replay["published"] == 0
        assert all(not counts["accepted"] and not counts["rejected"] for counts in replay["sources"].values()), replay
    finally:
        engine.dispose()


@pytest.mark.anyio
async def test_combined_regions_in_workbench(access, sign_in, request_headers):
    """Exercise the imported development records through the real protected API."""
    from scripts.demo.seed_incidents import seed_incidents

    client, engine, _ = access
    seed_incidents(engine)
    result = import_operations(engine, OUTPUT)
    assert all(not counts["rejected"] for counts in result["sources"].values())
    await sign_in()
    nyc = {"X-RideDesk-Region": "NYC"}
    blr = {"X-RideDesk-Region": "Bengaluru"}
    boards = []
    for headers, city in ((nyc, "NYC"), (blr, "Bengaluru")):
        items = (await client.get("/incidents", headers=headers)).json()["items"]
        assert len(items) == 5 and all(i["city"] == city for i in items)
        boards.append({i["incident_id"] for i in items})
    assert boards[0].isdisjoint(boards[1])
    tickets = (await client.get("/tickets", headers=nyc)).json()["items"]
    assert len(tickets) == 10
    path = "/tickets/" + tickets[0]["ticket_id"] + "/analysis"
    assert (await client.post(path, headers=blr | request_headers)).status_code == 404
    response = await client.post(path, headers=nyc | request_headers)
    assert response.status_code == 200
    assert response.json()["currency"] == "USD"
    assert "NYC-fare" in str(response.json()["evidence"])
