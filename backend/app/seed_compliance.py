"""Provision optional synthetic licence reviews in the restricted local database."""

import os
import sys
from getpass import getpass
from hashlib import sha256
from io import BytesIO

from PIL import Image, ImageDraw, ImageFont
from sqlalchemy.orm import Session

from .database import open_database
from .models import Account, DriverLicence, DriverReview, Role
from .security.access import PASSWORDS, permissions

REVIEWER = "ADM-02"
DEMOS = (
    ("LC-55120", "D-55120", "DEMO55120A", "DEMO55120B", "2028-12-31"),
    ("LC-55121", "D-55121", "DEMO55121A", "DEMO55121A", "2028-12-31"),
    ("LC-55122", "D-55122", "DEMO55122A", "DEMO55122A", "2020-01-01"),
    ("LC-55123", "D-55123", "DEMO55123A", None, "2028-12-31"),
)


def licence_image(identifier: str | None, expiry: str) -> bytes:
    image = Image.new("RGB", (800, 320), "#f5faf8")
    draw = ImageDraw.Draw(image)
    draw.text((25, 16), "SYNTHETIC LICENCE  /  VOID", fill="black", font=ImageFont.load_default(size=32))
    draw.line((24, 67, 525, 67), fill="#88a49a", width=2)
    # A hand-drawn placeholder spans the header boundary, so the portrait mask is exercised.
    draw.rectangle((575, 52, 765, 284), fill="#d0e7dd")
    draw.ellipse((621, 76, 718, 175), fill="#a2644d")
    draw.ellipse((644, 117, 657, 130), fill="#241e1b")
    draw.ellipse((682, 117, 695, 130), fill="#241e1b")
    draw.arc((651, 125, 688, 153), 0, 180, fill="#241e1b", width=3)
    draw.rounded_rectangle((596, 174, 744, 270), radius=25, fill="#355777")
    if identifier:
        font = ImageFont.load_default(size=31)
        draw.text((28, 110), f"LICENCE: {identifier}", fill="black", font=font)
        draw.text((28, 186), f"EXPIRES: {expiry}", fill="black", font=font)
    else:
        # A blank/corrupted crop must not be treated as a valid extracted document.
        draw.rectangle((26, 108, 520, 235), fill="#cdd7d6")
    output = BytesIO()
    image.save(output, format="PNG")
    return output.getvalue()


def seed_compliance(db: Session, *, interactive=False):
    account = db.get(Account, REVIEWER)
    if not account:
        password = os.environ.get("COPILOT_COMPLIANCE_PASSWORD", "")
        if not password and interactive:
            password = getpass(f"Set a separate password for {REVIEWER} (12–256 characters): ")
        if not 12 <= len(password) <= 256:
            raise SystemExit("Set a 12–256 character COPILOT_COMPLIANCE_PASSWORD.")
        account = Account(id=REVIEWER, role=Role.ADMIN, grants=["compliance"],
                          password_hash=PASSWORDS.hash(password))
        db.add(account)
        db.flush()
    if account.role != Role.ADMIN or "compliance" not in permissions(account):
        raise SystemExit("The existing compliance account is unavailable.")
    for n, (reference, driver, prior, current, expiry) in enumerate(DEMOS, 1):
        if db.get(DriverReview, reference):
            continue
        db.add(DriverReview(id=reference, assigned_to=REVIEWER, driver_id=driver,
                            evidence_version="synthetic-licence-v2", document_count=2))
        db.flush()
        # The originals are generated into SQLite and never exposed as static files.
        for slot, identifier, expires in (("prior", prior, "2026-12-31"), ("current", current, expiry)):
            image = licence_image(identifier, expires)
            db.add(DriverLicence(id=f"DOC-C{n:02}-{slot}", review_id=reference, slot=slot,
                                 image=image, fingerprint=sha256(image).hexdigest()))
    db.flush()


if __name__ == "__main__":
    engine = open_database()
    try:
        with Session(engine) as session, session.begin():
            seed_compliance(session, interactive=sys.stdin.isatty())
    finally:
        engine.dispose()
    print("Synthetic licence reviews available for ADM-02.")
