"""Create assigned Workbench examples from the synthetic Bengaluru incident trips."""

from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import open_database
from app.models import Account, AuditEvent, StoredTrip, Ticket
from app.security.access import permissions
from app.services.tickets.intake import RiderReport, owned_report_trip, record_report

# A small sample of individual reports, separate from the incident signal ledger.
CASES = (
    ("TKT-601", "T-301", "payment", "I see two completed payments for one trip. Please check the charges.", "ADM-01"),
    ("TKT-602", "T-302", "payment", "One charge is pending alongside my completed payment.", "OP-01"),
    ("TKT-603", "T-303", "payment", "Can you confirm whether the payment went through?", "OP-01"),
    ("TKT-604", "T-INC-1", "lost_item", "I left my green backpack in the back seat.", "ADM-01"),
    ("TKT-605", "T-INC-2", "safety", "The trip ended. The driver was speeding.", None),
    ("TKT-606", "T-INC-3", "safety", "I noticed unsafe turns on my completed ride.", None),
    ("TKT-607", "T-INC-4", "safety", "The driver threatened me. I am safe now.", None),
)


def seed_bengaluru_tickets(engine):
    created = 0
    with Session(engine) as db, db.begin():
        db.connection().exec_driver_sql("BEGIN IMMEDIATE")
        for ref, trip_id, category, description, owner in CASES:
            if db.get(Ticket, ref):
                marker = db.scalar(select(AuditEvent.id).where(
                    AuditEvent.ticket_id == ref, AuditEvent.event == "bengaluru_demo_seeded"))
                if marker is None:
                    raise ValueError(f"{ref} already exists outside the Bengaluru demo")
                continue
            trip = db.get(StoredTrip, trip_id)
            if (not trip or trip.provenance != "synthetic:Bengaluru:v1"
                    or not owned_report_trip(db, trip_id, trip.rider_id)):
                raise ValueError("Load the Bengaluru incident exercises before seeding Workbench tickets.")
            report = RiderReport(rider_id=trip.rider_id, trip_id=trip_id, type=category, description=description,
                                 reported_at=datetime.fromisoformat(trip.dropoff_time) + timedelta(minutes=5))
            record_report(db, report, source_ticket_id=ref, allow_sample_replay=False, verified_rider_trip=True)
            ticket = db.get(Ticket, ref)
            if ticket.category != category or (ticket.access_label == "safety") != (owner is None):
                raise ValueError(f"Unexpected routing for {ref}")
            if owner:
                reviewer = db.get(Account, owner)
                if not reviewer or "support" not in permissions(reviewer):
                    raise ValueError("Seed the Support and Admin demo accounts first.")
                ticket.assigned_to = owner
            db.add(AuditEvent(ticket_id=ref, event="bengaluru_demo_seeded",
                              occurred_at=datetime.now(timezone.utc).isoformat()))
            created += 1
    return created


if __name__ == "__main__":
    engine = open_database()
    try:
        print(f"Created {seed_bengaluru_tickets(engine)} Bengaluru tickets.")
    finally:
        engine.dispose()
