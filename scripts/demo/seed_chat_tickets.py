"""Add ten synthetic Workbench cases without replacing existing tickets or accounts."""

from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import open_database
from app.models import Account, AuditEvent, ReportOriginal, SafetyQueueItem, SourceEvent, Ticket
from app.security.access import permissions
from app.seeds import load_sample
from app.seeds.demo import seed_admin_trip
from app.services.tickets.intake import RiderReport, record_report
from app.services.tickets.policy import verified_report_trip
from app.settings import CAPSTONE_DIR, DatabaseSettings
from scripts.demo.seed_ticket_demo import add_payment_examples


CASES = (
    (501, "ADM-01", "fare_dispute", "The quote was ₹380, but I paid ₹640. A ₹40 correction appeared later. Please check the extra distance and whether another refund is due."),
    (502, "ADM-01", "payment", "The ₹640 card payment still shows as pending after drop-off. I see no completed debit. Should I try paying again?"),
    (503, "ADM-01", "lost_item", "I left a navy backpack with a yellow zipper under the rear seat. I noticed five minutes after drop-off. How can I arrange a return without sharing my number?"),
    (504, "ADM-01", "route", "The booking showed 10 km but the receipt shows 13 km. I did not request an extra stop. Can you check the measured distance?"),
    (505, "ADM-01", "payment", "The app showed a pending payment and then a decline for ₹640. I have not retried. Please confirm the latest payment status."),
    (506, "ADM-01", "safety", "I cannot exit the vehicle. The ride is still in progress and I cannot find my trip number. I need immediate help."),
    (511, "OP-01", "fare_dispute", "I was quoted ₹380 and charged ₹640 after a longer route. A ₹40 adjustment is already on my receipt. How much is still refundable?"),
    (512, "OP-01", "payment", "I see two completed ₹640 payments for this one ride, one minute apart. Please review both before issuing any adjustment."),
    (513, "OP-01", "lost_item", "My silver headphones in a green case slipped between the rear seats. I checked my bag after drop-off. Can you contact the driver through the app?"),
    (514, "OP-01", "route", "The trip meter showed 13 km. Please compare it to the planned distance and check if there was a detour."),
)


def add_cases(db):
    for owner, grants in (("ADM-01", {"support", "safety_team"}), ("OP-01", {"support"})):
        account = db.get(Account, owner)
        if not account or not account.active or not grants <= set(permissions(account)):
            raise ValueError("Missing demo reviewer or grant")
    created = 0
    for number, owner, category, description in CASES:
        ref = f"TKT-{number}"
        trip = None if category == "safety" else f"T-{number}"
        if db.get(Ticket, ref):
            marker = db.scalar(select(AuditEvent.id).where(
                AuditEvent.ticket_id == ref, AuditEvent.event == "chat_demo_seeded"))
            if marker is None:
                raise ValueError(f"Existing ticket {ref} is not a chat fixture")
            continue
        if trip and db.get(SourceEvent, ("trips", trip)):
            raise ValueError(f"Existing trip {trip} cannot be reused")
        reported = datetime(2026, 12, 15, 10, tzinfo=timezone.utc) + timedelta(minutes=15 * (number - 501))
        report = RiderReport(rider_id="R-101", type=category, trip_id=trip, description=description,
                             reported_at=reported if trip else datetime.now(timezone.utc),
                             safety_indicators={"immediate_danger": True, "ongoing": True} if not trip else {})
        record_report(db, report, source_ticket_id=ref, allow_sample_replay=False)
        ticket = db.get(Ticket, ref)
        if ticket.category != category:
            raise ValueError(f"Unexpected triage for {ref}")
        if trip:
            ticket.assigned_to = owner
            template = load_sample("fare.json")
            if number == 514:
                template["trace"]["planned_metres"] = 13000
            seed_admin_trip(db, ticket, report, template=template)
            if number in (505, 512):
                add_payment_examples(db, trip, "failed" if number == 505 else "duplicate")
            if not verified_report_trip(db, ticket, db.get(ReportOriginal, ref)):
                raise ValueError(f"Missing verified trip for {ref}")
        elif ticket.assigned_to != owner or db.get(SafetyQueueItem, ref).severity != "S1":
            raise ValueError("Expected immediate restricted routing")
        db.add(AuditEvent(ticket_id=ref, event="chat_demo_seeded", occurred_at=datetime.now(timezone.utc).isoformat()))
        created += 1
    return created


if __name__ == "__main__":
    path = CAPSTONE_DIR / DatabaseSettings().database_path
    if not path.is_file():
        raise SystemExit("Seed the demo accounts first.")
    engine = open_database(path)
    with Session(engine) as db, db.begin():
        count = add_cases(db)
    engine.dispose()
    print(f"Created {count} chat tickets.")
