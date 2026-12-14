"""Provision synthetic accounts explicitly, without printing or storing clear passwords."""

import sys
from collections import Counter
from getpass import getpass

from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.orm import Session

from ..database import open_database
from ..models import Account, DriverEarning, ReportOriginal, RestrictedSampleContact, Role, SourceEvent, SuspensionReview, Ticket
from ..security.access import ADMIN_GRANTS, PASSWORDS
from ..services.evidence.geography import seed_geography
from ..services.operations.ingest import Importer
from ..settings import SeedPasswords
from ..ticket_ids import canonical_ticket_id
from ..services.tickets.intake import RiderReport, SAMPLES, record_report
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
    loader = Importer(db.get_bind(), sample["anchors"])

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
    for source, rows in records.items():
        batch = [loader.validate(source, row) for row in rows]
        counts = Counter()
        # The demo is ready immediately. Live batches still wait for replay.
        _, linked = loader.stage(db, source, batch, counts, publish=True)
        if counts["accepted"] != len(rows):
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


def seed_workbench(db: Session) -> None:
    # Use regular intake so the same triage and assignment rules apply to the examples.
    examples = load_sample("workbench.json")
    for ticket_id, fields in examples.items():
        ticket_id = canonical_ticket_id(ticket_id)
        if db.get(Ticket, ticket_id) is None:
            record_report(db, RiderReport.model_validate(fields), source_ticket_id=ticket_id)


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
