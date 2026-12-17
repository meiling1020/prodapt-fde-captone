"""Add a labelled day of synthetic operational activity to the local demo database."""

from collections import Counter
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import open_database
from app.models import (
    Account, ActionProposal, AuditEvent, SafetyAdvisory, SafetyQueueItem, SafetySeverityChange,
    SourceEvent, Ticket, TicketAssignmentAudit, TraceEvent, TripSource,
)
from app.security.access import permissions
from app.seeds.demo import seed_admin_trip
from app.services.actions import approvals, simulator
from app.services.evidence.geography import seed_geography
from app.services.operations.ingest import Importer
from app.services.tickets.intake import RiderReport, allocate_ticket_id, record_report
from app.settings import CAPSTONE_DIR, DatabaseSettings
from scripts.demo.seed_safety_mix import SCENARIOS


MARKER = "synthetic_operations_rehearsal"
# Severity, time since validation in minutes, receipt seconds, acknowledgement seconds,
# and, for S1, simulated commit seconds. A missing acknowledgement leaves open work.
SAFETY = (
    ("S1", 33, 3, 45, 4), ("S1", 27, 11, 80, 14), ("S1", 19, 42, 210, 68),
    ("S1", 8, 7, None, 9),
    ("S2", 100, 105, 385, None), ("S2", 81, 321, 1180, None),
    ("S2", 59, 245, None, None), ("S2", 9, 91, None, None),
    ("S3", 327, 294, 3600, None), ("S3", 303, 981, 14820, None),
    ("S3", 285, 488, None, None), ("S3", 81, 189, None, None),
    ("S4", 620, 400, 15480, None), ("S4", 315, 830, 7920, None),
    ("S4", 124, 335, None, None),
    (None, 87, 12, None, None), (None, 49, 20, None, None), (None, 13, 8, None, None),
)


def mark(db, ticket_id, at):
    db.add(AuditEvent(ticket_id=ticket_id, event=MARKER, occurred_at=at.isoformat()))


def seed_safety(db, prefix, reviewer, end):
    for index, (severity, age, receipt, ack, commit) in enumerate(SAFETY, 1):
        key = f"{prefix}-SAFE-{index:02d}"
        start = end - timedelta(minutes=age)
        ref, _, _ = record_report(db, RiderReport(
            rider_id=f"R-{key}", type="safety", description=SCENARIOS[severity][0], reported_at=start,
        ), validated_at=start, replay_key=key, allow_sample_replay=False)
        case, queue = db.get(Ticket, ref), db.get(SafetyQueueItem, ref)
        if queue is None or queue.severity != severity:
            raise ValueError("Unexpected rehearsal triage decision")
        received = (start + timedelta(seconds=receipt)).isoformat()
        queue.queue_received_at = received
        event = db.scalar(select(AuditEvent).where(
            AuditEvent.ticket_id == ref, AuditEvent.event.in_(("s1_queued", "safety_review_queued"))))
        event.occurred_at = received

        # Replay only the marked fixtures. Keep their narratives out of live model jobs.
        advisory = db.get(SafetyAdvisory, ref)
        if advisory is not None:
            db.delete(advisory)
        if case.assigned_to != reviewer.id:
            db.add(TicketAssignmentAudit(ticket_id=ref, actor_id=reviewer.id, previous_assignee=case.assigned_to,
                                         assignee=reviewer.id, occurred_at=received))
            case.assigned_to = reviewer.id
        if commit is not None:
            db.add(TraceEvent(ticket_id=ref, stage="s1_durable_routing", outcome="late" if commit > 60 else "met",
                              duration_ms=commit * 1000, occurred_at=(start + timedelta(seconds=commit)).isoformat()))
        if ack is not None:
            queue.human_acknowledged_at = (start + timedelta(seconds=ack)).isoformat()
            case.status = "in_review"
            db.add(AuditEvent(ticket_id=ref, actor_id=reviewer.id, event="safety_acknowledged",
                              occurred_at=queue.human_acknowledged_at))
        if severity is None and index <= 17:
            classified_at = start + timedelta(minutes=14 if index == 16 else 23)
            queue.severity = "S3"
            db.add(SafetySeverityChange(ticket_id=ref, actor_id=reviewer.id, previous_severity=None,
                                        severity="S3", reason="report_review", occurred_at=classified_at.isoformat()))
        mark(db, ref, start)


def publish(db, loader, source, rows):
    counts = Counter()
    batch = [loader.validate(source, row) for row in rows]
    _, linked = loader.stage(db, source, batch, counts, publish=True)
    if counts["accepted"] != len(rows):
        raise ValueError("Conflicting rehearsal evidence")
    loader.remember(source, linked)


def seed_incidents(db, prefix, end):
    anchors = seed_geography(db)
    anchors.update({"161": (40.756, -73.986), "162": (40.754, -73.977)})
    nyc_source = "synthetic:operations-rehearsal:NYC"
    if db.get(TripSource, nyc_source) is None:
        db.add(TripSource(provenance=nyc_source, city="NYC", prefix=False))
    db.flush()
    scenarios = (
        ("Bengaluru", "A", "B", "INR", "synthetic:Bengaluru:v1", "payments", "timeout_retry",
         "Synthetic playback: the payment timed out before the receipt arrived.", 32, 8),
        ("NYC", "161", "162", "USD", nyc_source, "maps", "route_offset",
         "Synthetic playback: a map error moved the route away from the planned streets.", 18, 5),
    )
    loader = Importer(db.get_bind(), anchors)
    for index, (city, pickup, dropoff, currency, provenance, service, family, text, volume, alert_count) in enumerate(scenarios):
        start = end.replace(minute=0 if end.minute < 30 else 30, second=0, microsecond=0)
        start -= timedelta(minutes=30 * (index + 1))
        key = f"{prefix}-{service}"
        amount = "380.00" if currency == "INR" else "24.50"
        trips, contacts, payments = [], [], []
        common = dict(city=city, zone=pickup, service=service, error_family=family)
        for number in range(volume):
            trip = f"T-{key}-{number:02d}"
            at = start + timedelta(seconds=25 * number + 30)
            trips.append(dict(trip_id=trip, rider_id=f"R-{key}-{number:02d}", driver_id=f"D-{key}-{number:02d}",
                              request_time=(at - timedelta(minutes=15)).isoformat(),
                              pickup_time=(at - timedelta(minutes=13)).isoformat(),
                              dropoff_time=(at - timedelta(minutes=1)).isoformat(), pickup_zone=pickup,
                              dropoff_zone=dropoff, estimated_fare=amount, final_fare=amount, currency=currency,
                              trip_miles=2.0, trip_time=720.0, provenance=provenance, evidence_version="rehearsal-v1"))
            message = "Synthetic playback: my ride was charged twice after the retry." if service == "payments" and number < 5 else text
            contacts.append(dict(common, ticket_id=f"{key}-contact-{number:02d}", channel="ticket",
                                 bitext_row=1, text=message, trip_id=trip, occurred_at=at.isoformat()))
            if service == "payments":
                statuses = ("settled", "settled") if number < 5 else ("failed", "settled")
                for attempt, status in enumerate(statuses, 1):
                    payments.append(dict(event_id=f"{trip}-event-{attempt}", payment_id=f"{trip}-payment-{attempt}",
                                         obligation=f"{trip}-fare", trip_id=trip, currency=currency, amount=amount,
                                         status=status, occurred_at=(at - timedelta(seconds=35 - attempt * 10)).isoformat()))
        alerts = [dict(common, event_id=f"{key}-alert-{number:02d}",
                       occurred_at=(start + timedelta(seconds=number * 30)).isoformat())
                  for number in range(alert_count)]
        for source, rows in (("trips", trips), ("payments", payments), ("alerts", alerts), ("tickets", contacts)):
            if rows:
                publish(db, loader, source, rows)
        for contact in contacts:
            event = db.get(SourceEvent, ("tickets", contact["ticket_id"]))
            ticket_id = event.payload["workbench_id"]
            advisory = db.get(SafetyAdvisory, ticket_id)
            if advisory is not None:
                db.delete(advisory)
            mark(db, ticket_id, datetime.fromisoformat(contact["occurred_at"]))


def seed_refunds(db, prefix, requester, reviewer, end):
    for number, minutes in enumerate((178, 83, 39), 1):
        key = f"{prefix}-REFUND-{number:02d}"
        start = end - timedelta(minutes=minutes)
        report = RiderReport(rider_id=f"R-{key}", trip_id=f"T-{key}", type="fare_dispute",
                             description="Synthetic playback: the fare was higher after a route detour.",
                             reported_at=start)
        ref, _, _ = record_report(db, report, validated_at=start, replay_key=key,
                                  allow_sample_replay=False)
        seed_admin_trip(db, db.get(Ticket, ref), report)
        advisory = db.get(SafetyAdvisory, ref)
        if advisory is not None:
            db.delete(advisory)
        mark(db, ref, start)
        action = approvals.submit(db, requester, approvals.draft(db, requester, ref, "refund"))
        if number <= 2:
            record = db.get(ActionProposal, action["action_id"])
            approvals.decide(db, reviewer, record, approvals.Decision(
                version=record.version, decision="approve", reason="evidence_and_policy_verified",
            ))
            simulator.apply(db, reviewer, record.id, simulator.EffectRequest(version=record.version))


def seed_rehearsal(engine, end):
    prefix = f"OPS-REHEARSAL-{end:%Y%m%d}"
    with Session(engine) as db, db.begin():
        db.connection().exec_driver_sql("BEGIN IMMEDIATE")
        # Older rehearsals stored the batch key directly as the ticket ID.
        key = f"{prefix}-SAFE-01"
        start_ref = f"TKT-{key}"
        if not db.get(Ticket, start_ref):
            start_ref = allocate_ticket_id(db, key)
        if db.get(Ticket, start_ref):
            if db.scalar(select(AuditEvent.id).where(AuditEvent.ticket_id == start_ref, AuditEvent.event == MARKER)):
                return False
            raise ValueError("An existing ticket conflicts with the rehearsal batch")
        reviewer, requester = db.get(Account, "ADM-01"), db.get(Account, "OP-01")
        fixture = db.get(SourceEvent, ("trips", "T-101"))
        if (not fixture or not fixture.processed_at or fixture.payload.get("provenance") != "fixture:local"
                or not reviewer or not requester or not {"safety_team", "refund_approval"} <= permissions(reviewer)
                or "support" not in permissions(requester)):
            raise ValueError("Use a seeded local demo database with the standard demo reviewers and fare evidence")
        seed_safety(db, prefix, reviewer, end)
        seed_incidents(db, prefix, end)
        seed_refunds(db, prefix, requester, reviewer, end)
    return True


if __name__ == "__main__":
    path = CAPSTONE_DIR / DatabaseSettings().database_path
    if not path.is_file():
        raise SystemExit("Set up the local demo database before replaying operations.")
    engine = open_database(path)
    try:
        created = seed_rehearsal(engine, datetime.now(timezone.utc))
        print("Added a labelled synthetic operations rehearsal." if created else "Today's operations rehearsal already exists.")
    finally:
        engine.dispose()
