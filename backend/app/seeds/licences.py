"""Load the reviewed synthetic licence fixtures into restricted SQLite storage."""

from hashlib import sha256

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import DriverLicence, DriverReview
from ..settings import SAMPLE_DIR
from ..tools.licence_documents import LicenceDocument, SYNTHETIC_LICENCE_VERSION, decode
from . import load_sample

LICENCE_DIR = SAMPLE_DIR / "licences"


def seed_licences(db: Session, reviewer_id: str | None = None) -> None:
    manifest = load_sample("licences/manifest.json")
    version = manifest["evidence_version"]
    if version != SYNTHETIC_LICENCE_VERSION:
        raise ValueError("Unsupported synthetic licence fixture version")
    reviewer_id = reviewer_id or manifest["reviewer"]
    images = {}
    # Validate all new sample bytes before changing any existing review.
    for filename, fingerprint in manifest["files"].items():
        path = LICENCE_DIR / filename
        if path.parent != LICENCE_DIR or path.suffix != ".jpg" or path.is_symlink():
            raise ValueError("Invalid synthetic licence fixture path")
        image = path.read_bytes()
        if sha256(image).hexdigest() != fingerprint:
            raise ValueError("Synthetic licence fixture checksum mismatch")
        with decode(LicenceDocument(image, fingerprint, version)):
            images[filename] = (image, fingerprint)

    for review in manifest["reviews"]:
        reference, driver = review["id"], review["driver_id"]
        documents = {document["id"]: document for document in review["documents"]}
        slots = {document["slot"] for document in documents.values()}
        if (len(slots) != len(review["documents"]) or not slots or slots - {"current", "prior"}):
            raise ValueError("Synthetic licence fixtures require distinct review slots")
        previous = db.get(DriverReview, reference)
        existing = {}
        if previous is None:
            db.add(DriverReview(id=reference, assigned_to=reviewer_id, driver_id=driver,
                                evidence_version=version, document_count=len(documents)))
            db.flush()
        else:
            if previous.driver_id != driver:
                continue
            if previous.evidence_version == version:
                if previous.assigned_to is None or previous.assigned_to in manifest["legacy_reviewers"]:
                    previous.assigned_to = reviewer_id
                continue
            if previous.evidence_version != manifest["previous_evidence_version"]:
                continue
            existing = {row.id: row for row in db.scalars(select(DriverLicence).where(
                DriverLicence.review_id == reference))}
            # Replace only the prior demo bytes listed in the manifest.
            if ({key: item.fingerprint for key, item in existing.items()} != review["replaces"]
                    or any(sha256(item.image).hexdigest() != item.fingerprint for item in existing.values())):
                continue
            previous.evidence_version = version
            previous.document_count = len(documents)
            if previous.assigned_to is None or previous.assigned_to in manifest["legacy_reviewers"]:
                previous.assigned_to = reviewer_id
            for key in existing.keys() - documents.keys():
                db.delete(existing[key])

        for identifier, document in documents.items():
            image, fingerprint = images[document["file"]]
            if item := existing.get(identifier):
                item.image, item.fingerprint = image, fingerprint
            else:
                db.add(DriverLicence(id=identifier, review_id=reference, slot=document["slot"],
                                     image=image, fingerprint=fingerprint))
    db.flush()
