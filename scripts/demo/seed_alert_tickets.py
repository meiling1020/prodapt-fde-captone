"""Add synthetic follow-ups to published demo alerts without changing the base fixtures."""

from collections import Counter
from datetime import datetime, timedelta
import re

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import open_database
from app.models import SourceEvent
from app.services.operations.incidents import correlate
from app.services.operations.ingest import Importer

# The last two messages lack a confirmed family. They exercise the separate
# additional-groups path. Keep settlement and payment membership baselines intact.
MESSAGES = {
    "maps": (
        "The route showed a detour to the wrong pickup street.",
        "Navigation sent the driver on a detour to a different street.",
        "The map was stuck after pickup and the route never changed.",
        "Navigation was stuck loading the map after pickup.",
        "I tried again after the map error but the destination was still wrong.",
        "The map error returned when I tried again to set the destination.",
        "The app shows a route offset near the pickup.",
        "The wrong route is still showing on the map.",
    ),
    "pricing": (
        "The price jumped after I booked my ride.",
        "My estimated price jumped between booking and pickup.",
        "The surge rate stayed high even after the coupon was applied.",
        "The surge price did not drop when I applied the discount.",
        "The surge estimate was stuck loading after I changed the destination.",
        "The surge price was stuck and the app kept loading.",
        "The surge multiplier changed after booking.",
        "There was a price spike at pickup.",
    ),
    "location": (
        "The car marker jumped to another street near pickup.",
        "The driver position jumped between two streets.",
        "The GPS marker was stuck at pickup after the ride started.",
        "The map marker was stuck at the pickup location.",
        "I tried again but the GPS location changed to the wrong street.",
        "The driver location changed after I tried again to refresh the map.",
        "There was a position jump on the map.",
        "The GPS jumped before pickup.",
    ),
    "fares": (
        "The wrong fare appeared on my receipt after dropoff.",
        "The receipt shows the wrong fare for this trip.",
        "The toll was charged twice on the ride receipt.",
        "I see a duplicate charge for the same toll.",
        "The coupon discount was missing from my final fare.",
        "The final fare did not include the discount I applied.",
        "The receipt shows a tariff mismatch.",
        "The wrong fare rule was applied to this trip.",
    ),
    "payments": (
        "The payment timed out and I tried again.",
        "The app showed a timeout during the payment retry.",
    ),
}


def base_ticket(city, service, zone, ref):
    if city == "NYC":
        return re.fullmatch(r"C-OPS-[0-4]-[0-9]{3}", ref)
    # The 9000 series belongs to standalone scenarios with their own ticket counts.
    match = re.fullmatch(rf"demo-{service}-{re.escape(zone)}-ticket-([0-9]{{1,4}})", ref)
    return city == "Bengaluru" and match is not None and int(match[1]) < 9000


def followups(db, item):
    messages = MESSAGES.get(item.service)
    if not messages:
        return []
    # Use one zone per incident, preferring the largest original fixture cohort.
    linked = SourceEvent.payload["workbench_id"].as_string()
    refs_by_id = dict(db.execute(select(linked, SourceEvent.reference).where(
        SourceEvent.source == "tickets", linked.in_([ref for z in item.zones for ref in z.tickets]))).all())
    cohorts = [(sorted(refs_by_id[r] for r in z.tickets if base_ticket(item.city, item.service, z.zone, refs_by_id[r])), z.zone)
               for z in item.zones]
    refs, zone = min(cohorts, key=lambda pair: (-len(pair[0]), pair[1]))
    if not refs:
        return []
    records = []
    for index, text in enumerate(messages):
        anchor = db.get(SourceEvent, ("tickets", refs[index % len(refs)]))
        at = min(datetime.fromisoformat(anchor.event_time) + timedelta(seconds=30 + index),
                 item.end - timedelta(seconds=1))
        family = item.error_family if index < len(messages) - 2 else "unclassified"
        records.append(dict(ticket_id=f"demo-followup-{item.city}-{item.service}-{anchor.reference}-{index}",
                            trip_id=anchor.trip_id, channel="ticket", city=item.city, zone=zone,
                            service=item.service, error_family=family, occurred_at=at.isoformat(),
                            text=text, bitext_row=0))
    return records


def seed_alert_tickets(engine):
    counts = Counter()
    with Session(engine) as db, db.begin():
        db.connection().exec_driver_sql("BEGIN IMMEDIATE")
        records = [row for item in correlate(db, record=False) for row in followups(db, item)]
        if not records:
            return {}
        loader = Importer(engine)
        loader.load_links({row["trip_id"] for row in records})
        batch = [loader.validate("tickets", row) for row in records]
        if any(report is not None for _, _, report in batch):
            raise ValueError("Unexpected restricted fixture. No follow-ups saved.")
        loader.stage(db, "tickets", batch, counts, publish=True)
        if counts["rejected"]:
            raise ValueError("Conflicting fixture. No follow-ups saved.")
    return dict(counts)


if __name__ == "__main__":
    engine = open_database()
    try:
        print(seed_alert_tickets(engine) or "No eligible demo incidents found.")
    finally:
        engine.dispose()
