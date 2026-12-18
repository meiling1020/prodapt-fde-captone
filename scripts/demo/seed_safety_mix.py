"""Add a repeatable mix of synthetic reports for the Safety dashboard."""

from collections import Counter
from datetime import datetime, timezone
from random import Random

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import open_database
from app.models import AuditEvent, Base, RevealAudit, SafetyAdvisory, SafetyQueueItem, Ticket
from app.services.tickets.intake import RiderReport, allocate_ticket_id, record_report
from app.settings import CAPSTONE_DIR, DatabaseSettings


SCENARIOS = {
    "S1": ("I cannot get out of the vehicle safely right now.", "The driver refuses to stop and I am still inside."),
    "S2": ("The driver threatened me. I am safe now.", "I was assaulted on the ride and got home safely."),
    "S3": ("The ride ended. The driver was speeding.", "On my completed ride, the driver ran a red light.",
           "After drop-off, I wanted to report the unsafe turns on my ride."),
    "S4": ("Any update on my old safety case?", "Has my previous safety report been reviewed?"),
    None: ("Please review this incident.", "I would like to talk to someone about my last ride."),
}
WEIGHTS = (4, 14, 41, 31, 10)
BATCH_SIZE = 80
MARKER = "safety_demo_mix_seeded"


def migrate_demo_ticket(db, old_id, ticket_id):
    """Rename only a marked Safety fixture and keep its history in one transaction."""
    marker = db.scalar(select(AuditEvent.id).where(
        AuditEvent.ticket_id == old_id, AuditEvent.event == MARKER))
    if marker is None or db.get(Ticket, ticket_id):
        raise ValueError("Conflicting Safety demo ticket")
    db.connection().exec_driver_sql("PRAGMA defer_foreign_keys=ON")
    for table in Base.metadata.tables.values():
        for column in table.columns:
            if column.name in {"ticket_id", "follow_up_ticket_id"}:
                db.execute(table.update().where(column == old_id).values({column: ticket_id}))
    db.execute(RevealAudit.__table__.update().where(
        RevealAudit.resource_ref == old_id).values(resource_ref=ticket_id))
    db.execute(Ticket.__table__.update().where(Ticket.id == old_id).values(id=ticket_id))


def seed_safety_mix(engine):
    rng = Random(42)
    severities = rng.choices(list(SCENARIOS), weights=WEIGHTS, k=BATCH_SIZE)
    added = Counter()
    with Session(engine) as db, db.begin():
        db.connection().exec_driver_sql("BEGIN IMMEDIATE")
        for number, expected in enumerate(severities, 1):
            description = rng.choice(SCENARIOS[expected])
            suffix = f"DEMO-SAFETY-{number:03d}"
            ticket_id = allocate_ticket_id(db, f"safety-demo/{suffix}")
            old_id = f"TKT-{suffix}"
            if db.scalar(select(Ticket.id).where(Ticket.id == old_id)):
                migrate_demo_ticket(db, old_id, ticket_id)
                continue
            if db.get(Ticket, ticket_id):
                marker = db.scalar(select(AuditEvent.id).where(
                    AuditEvent.ticket_id == ticket_id, AuditEvent.event == MARKER))
                if marker is None:
                    raise ValueError(f"Existing ticket {ticket_id} is outside the Safety demo mix.")
                continue
            now = datetime.now(timezone.utc)
            report = RiderReport(rider_id=f"R-{suffix}", type="safety", description=description, reported_at=now)
            record_report(db, report, source_ticket_id=ticket_id, allow_sample_replay=False, validated_at=now)
            item = db.get(SafetyQueueItem, ticket_id)
            if item is None or item.severity != expected:
                raise ValueError(f"Unexpected triage for {ticket_id}.")
            # This batch exercises local triage and aggregates. Keep its sample text out of advisory jobs.
            advisory = db.get(SafetyAdvisory, ticket_id)
            if advisory is not None:
                db.delete(advisory)
            db.add(AuditEvent(ticket_id=ticket_id, event=MARKER, occurred_at=now.isoformat()))
            added[item.severity or "unknown"] += 1
    return dict(sorted(added.items()))


if __name__ == "__main__":
    path = CAPSTONE_DIR / DatabaseSettings().database_path
    if not path.is_file():
        raise SystemExit("Set up the demo database before adding Safety examples.")
    engine = open_database(path)
    try:
        added = seed_safety_mix(engine)
        print(f"Added {sum(added.values())} Safety demo reports: {added}")
    finally:
        engine.dispose()
