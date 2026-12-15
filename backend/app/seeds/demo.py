"""Provision synthetic accounts explicitly, without printing or storing clear passwords."""

import sys
from collections import Counter
from datetime import datetime, timedelta, timezone
from getpass import getpass

from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.orm import Session

from ..database import open_database
from ..models import (
    Account, AuditEvent, DriverEarning, ReportOriginal, RestrictedSampleContact, RiderAlias, Role,
    SourceEvent, SuspensionReview, Ticket,
)
from ..security.access import ADMIN_GRANTS, PASSWORDS, permissions
from ..services.evidence.geography import seed_geography
from ..services.operations.ingest import Importer
from ..settings import SeedPasswords
from ..ticket_ids import canonical_ticket_id
from ..services.tickets.intake import (
    REPORT_TRIP_SOURCES, RiderReport, SAMPLES, indicator_fields, publish_report_trip_link, record_report,
)
from ..services.tickets.triage import assess
from . import load_sample
from .licences import seed_licences

MIN_DEMO_PASSWORD_LENGTH = 8
DEMO_SETUP = load_sample("demo_setup.json")
DEMO_ACCOUNTS = DEMO_SETUP["accounts"]


def seed_accounts(db: Session, *, interactive: bool = False) -> None:
    """Create the local identities without committing a partial setup."""
    configured = SeedPasswords().model_dump(by_alias=True)
    passwords = set()
    for key, sample in DEMO_ACCOUNTS.items():
        role, grants, variable = Role(sample["role"]), sample["grants"], sample["password_env"]
        if variable not in configured or not set(grants) <= (ADMIN_GRANTS if role == Role.ADMIN else set()):
            raise ValueError("Invalid demo account fixture")
        account = db.get(Account, key)
        if account is not None:
            if account.role != role or (not account.active and not sample.get("restore_inactive", False)):
                raise SystemExit(f"Existing demo account {key} is unavailable.")
            if account.active and account.grants != grants:
                # Keep the stored password. Updating grants invalidates any older session.
                account.grants = grants.copy()
            if account.active:
                continue
        value = configured[variable].get_secret_value()
        # Local users can enter a missing password without saving it in shell history.
        if interactive and not value:
            value = getpass(f"Set password for {key} ({MIN_DEMO_PASSWORD_LENGTH}–256 characters, unique): ")
        if not MIN_DEMO_PASSWORD_LENGTH <= len(value) <= 256 or value in passwords:
            raise SystemExit(f"Set a distinct {MIN_DEMO_PASSWORD_LENGTH}–256 character password in {variable}.")
        passwords.add(value)
        # Argon2id adds a random salt, so equal passwords would produce different hashes.
        # The encoded hash carries the salt and settings needed for the next sign-in.
        password_hash = PASSWORDS.hash(value)
        if account is None:
            db.add(Account(id=key, role=role, grants=grants.copy(), password_hash=password_hash))
        else:
            # A fixture may opt in to restoring a retired account with new credentials.
            account.password_hash = password_hash
            account.grants = grants.copy()
            account.active = True
    # Insert accounts before creating tickets that reference them in the same transaction.
    db.flush()


def seed_evidence(db: Session, sample: dict, report: RiderReport) -> None:
    """Stage validated observations and the protected report in one transaction."""
    ticket_id = sample["case_id"]
    ref = report.trip_id
    trip = sample["trip"]
    policy = sample["policy"]

    # Supply shared references once. Process parents before their dependent records.
    records = {
        "trips": [dict(trip_id=ref, rider_id=report.rider_id, **trip)],
        "traces": [dict(trip_id=ref, **sample["trace"])],
        "points": [dict(trip_id=ref, **point) for point in sample["points"]],
        "policies": [policy],
        "fares": [dict(trip_id=ref, city=policy["city"], policy_id=policy["policy_id"],
                       currency=trip["currency"], **sample["fare"])],
        "payments": [dict(event_id=f"{ref}-{payment['status']}", payment_id=f"P-{ref}",
                          obligation=f"O-{ref}", trip_id=ref, currency=trip["currency"], **payment)
                     for payment in sample["payments"]],
        "disputes": [dict(case_id=ticket_id, trip_id=ref, type=report.type, description=report.description,
                          access_label="support", assigned_to=sample["assigned_to"], evidence_version=trip["evidence_version"])],
    }
    publish_demo_records(db, sample["anchors"], records)


def publish_demo_records(db: Session, anchors: dict, records: dict, *, replay: bool = False) -> None:
    loader = Importer(db.get_bind(), anchors)
    for source, rows in records.items():
        batch = [loader.validate(source, row) for row in rows]
        counts = Counter()
        # The demo is ready immediately. Live batches still wait for replay.
        _, linked = loader.stage(db, source, batch, counts, publish=True)
        if counts["accepted"] + (counts["duplicate"] if replay else 0) != len(rows):
            raise ValueError("Conflicting demo evidence")
        loader.remember(source, linked)


def seed_base(db: Session, *, interactive: bool = False) -> None:
    """Stage the demo logins and restore the bundled fare case if needed."""
    sample = load_sample("fare.json")
    ticket_id = canonical_ticket_id(sample["case_id"])
    reviewer = sample["assigned_to"]
    report = SAMPLES[ticket_id]
    case = db.get(Ticket, ticket_id)
    original = db.get(ReportOriginal, ticket_id)
    evidence = db.get(SourceEvent, ("disputes", ticket_id))
    if case and (case.access_label != "support" or case.category != report.type
                 or case.assigned_to not in (None, reviewer)
                 or not original or original.trip_id != report.trip_id):
        raise SystemExit("The existing fare case does not match the demo.")

    seed_geography(db)
    seed_accounts(db, interactive=interactive)
    # Install the restricted fixture without creating or routing a Safety report.
    contacts = load_sample("restricted_contacts.json")
    for sample_id, phone in contacts.items():
        if sample_id not in SAMPLES or assess(SAMPLES[sample_id]) is None:
            raise ValueError("Unexpected restricted contact fixture")
        db.execute(insert(RestrictedSampleContact).values(ticket_id=sample_id, phone=phone).on_conflict_do_nothing())
    update_urgent_demo_category(db)
    if case:
        case.assigned_to = reviewer
    if not evidence:
        seed_evidence(db, sample, report)
    elif not case or not evidence.processed_at or evidence.trip_id != report.trip_id:
        raise SystemExit("The existing fare evidence does not match the demo.")

    for sample_id, reviewer in DEMO_SETUP["unassigned_safety_reviewers"].items():
        safety = db.get(Ticket, canonical_ticket_id(sample_id))
        if safety and safety.access_label == "safety" and safety.assigned_to is None:
            safety.assigned_to = reviewer


def update_urgent_demo_category(db: Session) -> None:
    """Correct the submitted category on the exact legacy TKT-202 synthetic fixture."""
    ticket_id = "TKT-202"
    fixture = SAMPLES[ticket_id]
    ticket = db.get(Ticket, ticket_id)
    original = db.get(ReportOriginal, ticket_id)
    rider = db.get(RiderAlias, fixture.rider_id)
    if (ticket and ticket.access_label == ticket.category == "safety" and not ticket.deleted_at
            and original and rider and original.submitted_type == "fare_dispute"
            and original.rider_alias == rider.alias and original.trip_id is None
            and original.description == fixture.description
            and original.reported_at == fixture.reported_at.astimezone(timezone.utc).isoformat()
            and original.indicators == indicator_fields(fixture.safety_indicators.model_dump())):
        original.submitted_type = fixture.type
        db.add(AuditEvent(ticket_id=ticket_id, event="sample_category_corrected",
                          occurred_at=datetime.now(timezone.utc).isoformat()))


def seed_suspension(db: Session) -> None:
    sample = load_sample("suspension.json")
    ticket_id = canonical_ticket_id(sample["case_id"])
    if db.get(SuspensionReview, ticket_id) is not None:
        return
    case = db.get(Ticket, ticket_id)
    reviewer = sample["review"]["reviewed_by"]
    if case and (case.access_label != "safety" or case.category != "safety"
                 or case.assigned_to not in (None, reviewer) or not db.get(ReportOriginal, ticket_id)):
        raise SystemExit("The existing suspension case does not match the demo.")
    # The safety review is independent of the licence/OCR example.
    # Replaying verifies the original report before restoring its bundled review.
    record_report(db, RiderReport.model_validate(sample["report"]), source_ticket_id=ticket_id)
    if case and case.assigned_to is None:
        case.assigned_to = reviewer
    db.add(SuspensionReview(ticket_id=ticket_id, **sample["review"]))


def seed_admin_trip(db: Session, ticket: Ticket, report: RiderReport, *, template: dict | None = None) -> None:
    """Give a known synthetic report its own trip and applicable published evidence."""
    original = db.get(ReportOriginal, ticket.id)
    rider = db.get(RiderAlias, report.rider_id)
    if (not report.trip_id or not original or not rider or original.rider_alias != rider.alias
            or ticket.deleted_at or ticket.access_label != "support" or ticket.category != report.type
            or original.description != report.description or original.submitted_type != report.type
            or original.reported_at != report.reported_at.astimezone(timezone.utc).isoformat()
            or original.trip_id not in (None, report.trip_id)):
        return

    if template is None:
        template = load_sample("fare.json")
    dropoff = datetime.fromisoformat(template["trip"]["dropoff_time"])
    offset = report.reported_at - timedelta(minutes=5) - dropoff

    def shift(row, *fields):
        return {**row, **{field: (datetime.fromisoformat(row[field]) + offset).isoformat() for field in fields}}

    ref = report.trip_id
    trip = shift(template["trip"], "request_time", "pickup_time", "dropoff_time")
    records = {"trips": [dict(trip, trip_id=ref, rider_id=report.rider_id, driver_id=f"D-{ref[2:]}")]}
    if report.type in ("fare_dispute", "route"):
        records["traces"] = [dict(template["trace"], trip_id=ref)]
        records["points"] = [dict(shift(point, "occurred_at"), trip_id=ref) for point in template["points"]]
    if report.type == "fare_dispute":
        policy = template["policy"]
        records["policies"] = [policy]
        records["fares"] = [dict(template["fare"], trip_id=ref, city=policy["city"],
                                policy_id=policy["policy_id"], currency=trip["currency"])]
    if report.type in ("fare_dispute", "payment"):
        events = template["payments"] if report.type == "fare_dispute" else [
            {"status": "pending", "amount": trip["final_fare"], "occurred_at": template["trip"]["dropoff_time"]},
        ]
        records["payments"] = [dict(shift(event, "occurred_at"), event_id=f"{ref}-{event['status']}",
                                    payment_id=f"P-{ref}", obligation=f"O-{ref}", trip_id=ref,
                                    currency=trip["currency"]) for event in events]

    publish_demo_records(db, template["anchors"], records, replay=True)
    published_trip = db.get(SourceEvent, ("trips", ref))
    if not published_trip or not published_trip.processed_at or published_trip.payload.get("rider_id") != report.rider_id:
        raise ValueError("Demo trip unavailable for linking")
    source = REPORT_TRIP_SOURCES[report.type]
    link = db.get(SourceEvent, (source, ticket.id))
    if link and (link.trip_id != ref or link.payload.get("access_label") != "support" or not link.processed_at):
        raise ValueError("Conflicting demo report trip link")
    publish_report_trip_link(db, ticket.id, report, datetime.now(timezone.utc))
    if original.trip_id is None:
        original.trip_id = ref
        original.needs_trip_follow_up = False
        db.add(AuditEvent(ticket_id=ticket.id, event="sample_trip_linked", occurred_at=datetime.now(timezone.utc).isoformat()))


def seed_workbench(db: Session, *, examples: dict | None = None) -> None:
    # Use regular intake so the same triage and assignment rules apply to the examples.
    if examples is None:
        examples = load_sample("workbench.json")
    for ticket_id, fields in examples.items():
        ticket_id = canonical_ticket_id(ticket_id)
        ticket = db.get(Ticket, ticket_id)
        reviewer_id = DEMO_SETUP["admin_report_samples"].get(ticket_id)
        if reviewer_id:
            reviewer = db.get(Account, reviewer_id)
            if not reviewer or reviewer.role != Role.ADMIN or "support" not in permissions(reviewer):
                continue
        if ticket is not None and (not reviewer_id or ticket.assigned_to != reviewer_id):
            continue
        report = RiderReport.model_validate(fields)
        if ticket is None:
            record_report(db, report, source_ticket_id=ticket_id)
            ticket = db.get(Ticket, ticket_id)
            if reviewer_id:
                if ticket.access_label != "support":
                    raise ValueError("Admin report example must be a Support ticket")
                ticket.assigned_to = reviewer_id
        if reviewer_id:
            seed_admin_trip(db, ticket, report)


def seed_driver_records(db: Session) -> None:
    sample = load_sample("driver_records.json")
    loader = Importer(db.get_bind(), sample["anchors"])
    batch = [loader.validate("trips", trip) for trip in sample["trips"]]
    counts = Counter()
    _, linked = loader.stage(db, "trips", batch, counts, publish=True)
    if counts["rejected"]:
        raise ValueError("Conflicting demo driver trip")
    # Use recorded earnings. Rider charges do not establish what the driver earned.
    for fields in sample["earnings"]:
        if linked[fields["trip_id"]].currency != fields["currency"]:
            raise ValueError("Conflicting demo earnings currency")
        existing = db.get(DriverEarning, fields["id"])
        if existing is None:
            db.add(DriverEarning(**fields))
        elif any(getattr(existing, key) != value for key, value in fields.items()):
            raise ValueError("Conflicting demo driver earnings")


def seed(db: Session, *, interactive: bool = False) -> None:
    """Stage the full local demo in one transaction."""
    seed_base(db, interactive=interactive)
    seed_licences(db)
    seed_suspension(db)
    seed_workbench(db)
    seed_driver_records(db)
    # Keep history attached to retired identities and revoke their sign-in sessions.
    for key in DEMO_SETUP["retired_accounts"]:
        account = db.get(Account, key)
        if account is not None and account.active:
            account.active = False


if __name__ == "__main__":
    engine = open_database()
    try:
        with Session(engine) as session, session.begin():
            seed(session, interactive=sys.stdin.isatty())
    finally:
        engine.dispose()
