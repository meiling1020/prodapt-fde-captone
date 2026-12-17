"""Add the synthetic incident exercises to a seeded local demo in one transaction."""

import argparse
import json
from collections import Counter
from datetime import timedelta
from decimal import Decimal
from hashlib import sha256

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.models import ReportOriginal, SourceEvent, Ticket
from app.security.privacy import rider_alias

from app.database import open_database
from app.services.evidence.geography import seed_geography
from app.services.operations.ingest import Importer, workbench_payload
from app.settings import SAMPLE_DIR
from scripts.datasets.operations_data import START, bengaluru


def payment_trips(base, count, payments):
    """Reproducible journeys, retries and credits in the same half hour."""
    zone = base.pickup_zone
    for n in range(1, count + 1):
        ref = f"INC-{zone}-{n:04}"
        fare = 95 + (n * 37 + ord(zone)) % 720
        offset = timedelta(seconds=(n * 127) % 1380)
        trip = base.model_copy(update={
            "trip_id": f"T-{ref}", "rider_id": f"R-{ref}", "driver_id": f"D-{ref}",
            "estimated_fare": Decimal(fare), "final_fare": Decimal(fare),
            **{field: getattr(base, field) + offset for field in ("request_time", "pickup_time", "dropoff_time")},
        })

        def event(step, status, payment, amount=fare):
            payments.append(dict(event_id=f"evt-{ref}-{step}", payment_id=f"pay-{ref}-{payment}",
                                 trip_id=trip.trip_id, obligation=f"fare-{ref}", currency="INR",
                                 status=status, amount=str(amount),
                                 occurred_at=(trip.dropoff_time + timedelta(seconds=step * 25)).isoformat()))

        scenario = n % 40
        event(1, "failed" if 5 <= scenario <= 12 else "pending" if 13 <= scenario <= 18 else "settled", 1)
        if scenario <= 4:
            event(2, "settled", 2)
            if scenario in (3, 4):
                event(3, "correction", 2, fare if scenario == 3 else fare // 2)
        elif 5 <= scenario <= 9:
            event(2, "settled", 2)
        elif scenario in (19, 20):
            event(2, "settled", 1)  # Processor replay with a new event ID.
        text = ("I was charged twice after a retry." if scenario <= 4 else
                "The payment failed when I tried again." if scenario <= 12 else
                "My payment is still pending." if scenario <= 18 else
                "Payment timed out before the receipt arrived.")
        yield trip, text


def examples(*, legacy=False):
    trips = list(bengaluru())
    alerts, tickets, payments = [], [], []
    # Distinct half-hour windows. The two payment zones share one retry burst.
    scenarios = [
        (0, "payments", "timeout_retry", "A", 70, 1400),
        (0, "payments", "timeout_retry", "B", 50, 1000),
        (1, "maps", "route_offset", "A", 120, 120),
        (2, "pricing", "multiplier_spike", "B", 120, 120),
        (3, "location", "position_jump", "A", 120, 120),
        (4, "fares", "tariff_mismatch", "B", 120, 120),
    ]
    for hours, service, signal, zone, n_alerts, n_tickets in scenarios:
        start = START - timedelta(hours=hours)
        refs = ["T-301", "T-302"] if zone == "A" else ["T-303"]
        messages = {}
        if not hours and not legacy:
            base = trips[0 if zone == "A" else 2]
            for trip, text in payment_trips(base, n_tickets // 2 - len(refs), payments):
                trips.append(trip)
                refs.append(trip.trip_id)
                messages[trip.trip_id] = (trip.dropoff_time, text)
        if hours:
            base = trips[0 if zone == "A" else 2]
            refs = [f"T-INC-{hours}"]
            trips.append(base.model_copy(update={
                "trip_id": refs[0], **{field: getattr(base, field) - timedelta(hours=hours)
                                       for field in ("request_time", "pickup_time", "dropoff_time")},
            }))
        common = dict(city="Bengaluru", zone=zone, service=service, error_family=signal)
        prefix = f"demo-{service}-{zone}"
        for i in range(n_alerts):
            alerts.append(dict(common, event_id=f"{prefix}-alert-{i}",
                               occurred_at=(start + timedelta(seconds=i*10)).isoformat()))
        for i in range(n_tickets):
            ref = refs[i % len(refs)]
            at, text = start + timedelta(seconds=i), f"Synthetic {service} issue"
            if ref in messages:
                dropoff, text = messages[ref]
                at = dropoff + timedelta(seconds=95 + i % 65)
                if i >= len(refs):
                    at += timedelta(seconds=170)
                    text = "Following up. " + text
            tickets.append(dict(common, ticket_id=f"{prefix}-ticket-{i}", trip_id=ref,
                                text=text, channel="ticket", bitext_row=1,
                                occurred_at=at.isoformat()))
    for i, trip in enumerate(("T-301", "T-301", "T-302", "T-302", "T-303"), 1):
        payments.append(dict(event_id=f"demo-settlement-{i}", payment_id=f"demo-payment-{i}",
                             trip_id=trip, obligation=f"demo-{trip}", currency="INR", amount="380",
                             status="pending" if i == 4 else "settled",
                             occurred_at=(START + timedelta(seconds=i)).isoformat()))
    payments.append(payments[-1].copy())
    return {"trips": [t.model_dump(mode="json") for t in trips],
            "alerts": alerts, "tickets": tickets, "payments": payments}


def upgrade_demo_tickets(db, loader, rows):
    # Replace only exact v1 synthetic events. Other conflicts abort the transaction.
    stored = dict(db.execute(select(SourceEvent.reference, SourceEvent.fingerprint).where(
        SourceEvent.source == "tickets", SourceEvent.reference.like("demo-payments-%"))).all())
    if not stored:
        return
    for old, new in zip(examples(legacy=True)["tickets"], rows, strict=True):
        ref = old["ticket_id"]
        if old == new or ref not in stored:
            continue
        original, _, _ = loader.validate("tickets", old)
        if stored[ref] == original["fingerprint"]:
            row, item, _ = loader.validate("tickets", new)
            event = db.get(SourceEvent, ("tickets", ref))
            ticket_id = event.payload.get("workbench_id")
            if ticket_id:
                report = db.get(ReportOriginal, ticket_id)
                case = db.get(Ticket, ticket_id)
                if (case.access_label != "support" or case.deleted_at or report.description != old["text"]
                        or report.trip_id != old["trip_id"]):
                    raise ValueError("Demo source conflict. No incident changes saved.")
                # Keep the stable Workbench ID when upgrading the original synthetic payment cohort.
                report.trip_id = item.trip_id
                report.rider_alias = rider_alias(db, loader.trips[item.trip_id].rider_id)
                report.description = item.text
                report.reported_at = row["event_time"]
                case.created_at = row["event_time"]
                link = db.get(SourceEvent, ("payment_report_links", ticket_id))
                if link:
                    db.delete(link)
                db.flush()
            row["payload"] = workbench_payload(db, item, loader.trips[item.trip_id])
            db.execute(update(SourceEvent).where(SourceEvent.source == "tickets", SourceEvent.reference == ref,
                       SourceEvent.fingerprint == original["fingerprint"]).values(
                       **{key: row[key] for key in ("trip_id", "fingerprint", "payload", "event_time")}))


def sample_news():
    records = json.loads((SAMPLE_DIR / "incident_news.json").read_text(encoding="utf-8"))
    return [dict(record, event_id=sha256(f"demo-news:{key}".encode()).hexdigest())
            for key, record in records.items()]


def seed_incidents(engine, *, include_alerts=True, news_only=False):
    datasets = {"incident_news": sample_news()}
    if not news_only:
        datasets = {**examples(), **datasets}
    counts = Counter()
    with Session(engine) as db, db.begin():
        db.connection().exec_driver_sql("BEGIN IMMEDIATE")
        loader = Importer(engine, {} if news_only else seed_geography(db))
        for source, rows in datasets.items():
            if source == "alerts" and not include_alerts:
                continue
            if source == "tickets":
                upgrade_demo_tickets(db, loader, rows)
            for index in range(0, len(rows), 250):
                batch = [loader.validate(source, row) for row in rows[index:index+250]]
                _, links = loader.stage(db, source, batch, counts, publish=True)
                if counts["rejected"]:
                    raise ValueError("Demo source conflict. No incident changes saved.")
                loader.remember(source, links)
    return dict(counts)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--without-alerts", action="store_true", help="Load incident fixtures for the platform pull demo.")
    mode.add_argument("--news-only", action="store_true", help="Add locally bundled sample news to an existing database.")
    args = parser.parse_args()
    engine = open_database()
    try:
        print(seed_incidents(engine, include_alerts=not args.without_alerts, news_only=args.news_only))
    finally:
        engine.dispose()
