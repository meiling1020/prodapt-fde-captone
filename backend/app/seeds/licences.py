"""Load the reviewed synthetic licence fixtures into restricted SQLite storage."""

from hashlib import sha256

from sqlalchemy.orm import Session

from ..models import DriverLicence, DriverReview
from ..settings import SAMPLE_DIR
from ..tools.licence_documents import SYNTHETIC_LICENCE_VERSION
from . import load_sample

LICENCE_DIR = SAMPLE_DIR / "licences"


def seed_licences(db: Session, reviewer_id: str | None = None) -> None:
    manifest = load_sample("licences/manifest.json")
    version = manifest["evidence_version"]
    if version != SYNTHETIC_LICENCE_VERSION:
        raise ValueError("Unsupported synthetic licence fixture version")
    reviewer_id = reviewer_id or manifest["reviewer"]
    for review in manifest["reviews"]:
        reference = review["id"]
        driver = review["driver_id"]
        previous = db.get(DriverReview, reference)
        if previous:
            # Keep existing evidence and restore only unassigned or legacy demo reviews.
            if (previous.driver_id == driver and previous.evidence_version == version
                    and (previous.assigned_to is None or previous.assigned_to in manifest["legacy_reviewers"])):
                previous.assigned_to = reviewer_id
            continue

        documents = review["documents"]
        if sorted(document["slot"] for document in documents) != ["current", "prior"]:
            raise ValueError("Synthetic licence fixtures require current and prior documents")
        db.add(DriverReview(id=reference, assigned_to=reviewer_id, driver_id=driver,
                            evidence_version=version, document_count=len(documents)))
        db.flush()
        for document in documents:
            # Import only the digest-pinned sample bytes from this directory.
            path = LICENCE_DIR / document["file"]
            if path.parent != LICENCE_DIR or path.suffix != ".png" or path.is_symlink():
                raise ValueError("Invalid synthetic licence fixture path")
            image = path.read_bytes()
            fingerprint = sha256(image).hexdigest()
            if fingerprint != document["sha256"]:
                raise ValueError("Synthetic licence fixture checksum mismatch")
            db.add(DriverLicence(id=document["id"], review_id=reference, slot=document["slot"],
                                 image=image, fingerprint=fingerprint))
    db.flush()
