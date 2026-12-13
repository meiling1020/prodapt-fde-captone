"""Provision synthetic accounts explicitly, without printing or storing clear passwords."""

import json
import os
import sys
from collections import Counter
from getpass import getpass

from sqlalchemy import select
from sqlalchemy.orm import Session

from .database import open_database
from .models import Account, Case, ReportOriginal, Role, SourceEvent
from .security.access import PASSWORDS
from .services.ingest import Importer
from .services.intake import RiderReport, SAMPLE_DIR, SAMPLES

DEMO_ACCOUNTS = {
    "OP-01": (Role.SUPPORT, [], "COPILOT_SUPPORT_PASSWORD"),
    "OP-02": (Role.SUPPORT, [], "COPILOT_SECOND_SUPPORT_PASSWORD"),
    "ADM-01": (Role.ADMIN, ["safety_team"], "COPILOT_ADMIN_PASSWORD"),
    "D-100": (Role.DRIVER, [], "COPILOT_DRIVER_PASSWORD"),
}


def seed_accounts(db: Session, *, interactive: bool = False) -> None:
    """Create the local identities without committing a partial setup."""
    passwords = set()
    for key, (role, grants, variable) in DEMO_ACCOUNTS.items():
        value = os.environ.get(variable, "")
        # Local users can enter a missing password without saving it in shell history.
        if interactive and not value:
            value = getpass(f"Set password for {key} (12–256 characters, unique): ")
        if not 12 <= len(value) <= 256 or value in passwords:
            raise SystemExit(f"Set a distinct 12–256 character password in {variable}.")
        passwords.add(value)
        # Argon2id adds a random salt, so equal passwords would produce different hashes.
        # The encoded hash carries the salt and settings needed for the next sign-in.
        db.add(Account(id=key, role=role, grants=grants, password_hash=PASSWORDS.hash(value)))
    # Insert the accounts before the case references OP-01. Commit both steps together.
    db.flush()


def seed_evidence(db: Session, sample: dict, report: RiderReport) -> None:
    """Stage validated observations and the protected report in one transaction."""
    case_id = sample["case_id"]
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
        "disputes": [dict(case_id=case_id, trip_id=ref, type=report.type, description=report.description,
                          access_label="support", assigned_to="OP-01", evidence_version=trip["evidence_version"])],
    }
    for source, rows in records.items():
        batch = [loader.validate(source, row) for row in rows]
        counts = Counter()
        # The demo is ready immediately. Live batches still wait for replay.
        _, linked = loader.stage(db, source, batch, counts, publish=True)
        if counts["accepted"] != len(rows):
            raise ValueError("Conflicting demo evidence")
        loader.remember(source, linked)


def seed(db: Session, *, interactive: bool = False) -> None:
    """Provision a new demo or add evidence to an intact pre-evidence setup."""
    sample = json.loads((SAMPLE_DIR / "fare.json").read_text(encoding="utf-8"))
    case_id = sample["case_id"]
    policy_id = sample["policy"]["policy_id"]
    report = SAMPLES[case_id]
    case = db.get(Case, case_id)
    original = db.get(ReportOriginal, case_id)
    accounts = [db.get(Account, key) for key in DEMO_ACCOUNTS]
    # Never replace existing records or try to repair a partially populated ledger.
    existing = db.scalar(select(SourceEvent.reference).where(
        (SourceEvent.trip_id == report.trip_id) | (SourceEvent.reference.in_([case_id, policy_id]))))
    new = not any(accounts) and not case
    upgrade = all(accounts) and case and original and original.trip_id == report.trip_id
    if existing or not (new or upgrade):
        raise SystemExit("Demo records already exist. No changes made.")
    if new:
        seed_accounts(db, interactive=interactive)
    seed_evidence(db, sample, report)
    db.commit()


if __name__ == "__main__":
    engine = open_database()
    try:
        with Session(engine) as session:
            seed(session, interactive=sys.stdin.isatty())
    finally:
        engine.dispose()
