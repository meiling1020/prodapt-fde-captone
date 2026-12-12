"""Provision synthetic accounts explicitly, without printing or storing clear passwords."""

import os
import sys
from getpass import getpass

from sqlalchemy.orm import Session

from .database import open_database
from .models import Account, Case, Role
from .security.access import PASSWORDS
from .services.intake import SAMPLES, record_report

DEMO_ACCOUNTS = {
    "OP-01": (Role.SUPPORT, [], "COPILOT_SUPPORT_PASSWORD"),
    "OP-02": (Role.SUPPORT, [], "COPILOT_SECOND_SUPPORT_PASSWORD"),
    "ADM-01": (Role.ADMIN, ["safety_team"], "COPILOT_ADMIN_PASSWORD"),
    "D-100": (Role.DRIVER, [], "COPILOT_DRIVER_PASSWORD"),
}


def seed(db: Session, *, interactive: bool = False) -> None:
    """Create the demo accounts and assigned case together without overwriting existing data."""
    if db.get(Case, "C-101") or any(db.get(Account, key) for key in DEMO_ACCOUNTS):
        raise SystemExit("Demo records already exist. No changes made.")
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
    # Seed through the same protection and audit path used by the Rider form.
    record_report(db, SAMPLES["C-101"])
    db.commit()


if __name__ == "__main__":
    engine = open_database()
    try:
        with Session(engine) as session:
            seed(session, interactive=sys.stdin.isatty())
    finally:
        engine.dispose()
