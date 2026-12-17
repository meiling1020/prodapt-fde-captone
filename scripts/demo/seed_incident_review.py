"""Three additional Bengaluru investigations on 16 December 2026, in local time."""

from collections import Counter
from datetime import datetime, timedelta, timezone
from hashlib import sha256

from sqlalchemy.orm import Session

from app.database import open_database
from app.services.evidence.geography import seed_geography
from app.services.operations.ingest import Importer
from scripts.datasets.operations_data import bengaluru


START = datetime(2026, 12, 16, 4, 30, tzinfo=timezone.utc)  # 10:00 IST
CASES = (
    ("maps", "route_offset", "B", 6, [
        "The map sent the driver on a detour to the wrong street.",
        "The map sent the driver on a detour to the wrong street.",
        "Navigation showed a different street at pickup.",
        "The wrong route stayed on the map after pickup.",
        "The map was stuck loading at pickup.",
    ]),
    ("payments", "timeout_retry", "A", 5, [
        "I was charged twice after a payment retry.",
        "Payment timed out and I tried again.",
        "Payment timed out and I tried again.",
        "My payment is still pending.",
    ]),
    ("payments", "timeout_retry", "B", 3, [
        "Payment failed when I tried again.",
        "Payment timed out before the receipt arrived.",
    ]),
    ("pricing", "multiplier_spike", "A", 4, [
        "The price jumped after booking.",
        "The price jumped after booking.",
        "The surge price stayed high after I applied a coupon.",
        "The surge estimate was stuck loading.",
    ]),
)


def examples():
    trips = {trip.pickup_zone: trip for trip in bengaluru()}
    rows = {key: [] for key in ("trips", "alerts", "tickets", "incident_news", "payments")}
    for service, family, zone, alerts, messages in CASES:
        start = START + timedelta(hours={"maps": 0, "payments": 1, "pricing": 2}[service])
        common = dict(city="Bengaluru", service=service, error_family=family)
        prefix = f"review-{service}-{zone}"
        for i in range(alerts):
            rows["alerts"].append(dict(common, zone=zone, event_id=f"{prefix}-{i}",
                                       occurred_at=(start + timedelta(minutes=2 + i * 2)).isoformat()))
        if service == "maps" or (service == "payments" and zone == "A"):
            headline = ("Navigation detours reported at pickup" if service == "maps"
                        else "Payment retries reported across Bengaluru")
            rows["incident_news"].append(dict(common, event_id=sha256(prefix.encode()).hexdigest(),
                                              sample_headline=headline,
                                              occurred_at=(start + timedelta(minutes=8)).isoformat()))
        for i, message in enumerate(messages):
            ref = f"{prefix}-{i}"
            end = start + timedelta(minutes=3 + i * 2)
            trip = trips[zone].model_copy(update={
                "trip_id": f"T-{ref}", "driver_id": f"D-{ref}", "rider_id": f"R-{ref}",
                "request_time": end - timedelta(minutes=12), "pickup_time": end - timedelta(minutes=10),
                "dropoff_time": end,
            })
            rows["trips"].append(trip.model_dump(mode="json"))
            rows["tickets"].append(dict(common, zone=zone, ticket_id=f"demo-{service}-{zone}-ticket-{9000+i}",
                                        trip_id=trip.trip_id, channel="ticket", text=message, bitext_row=0,
                                        occurred_at=(end + timedelta(minutes=2)).isoformat()))
            if service == "payments":
                # Only the first Zone A retry has two distinct settlements.
                states = [("settled", "settled"), ("failed", "settled"), ("failed", "settled"), ("pending",)]
                for step, status in enumerate(states[i] if zone == "A" else ("failed", "settled")):
                    rows["payments"].append(dict(
                        event_id=f"evt-{ref}-{step}", payment_id=f"pay-{ref}-{step}", obligation="fare",
                        trip_id=trip.trip_id, amount="380", currency="INR", status=status,
                        occurred_at=(end + timedelta(seconds=20 + step * 30)).isoformat()))
    return rows


def seed_review(engine):
    counts = Counter()
    with Session(engine) as db, db.begin():
        db.connection().exec_driver_sql("BEGIN IMMEDIATE")
        loader = Importer(engine, seed_geography(db))
        for source, rows in examples().items():
            batch = [loader.validate(source, row) for row in rows]
            if any(report is not None for _, _, report in batch):
                raise ValueError("Unexpected restricted fixture. Nothing saved.")
            _, links = loader.stage(db, source, batch, counts, publish=True)
            if counts["rejected"]:
                raise ValueError("Source ID conflict. Nothing saved.")
            loader.remember(source, links)
    return dict(counts)


if __name__ == "__main__":
    engine = open_database()
    try:
        print(seed_review(engine))
    finally:
        engine.dispose()
