"""Local OCR and masking for digest-bound synthetic licences."""

import json
import re
import secrets
import subprocess
import sys
from datetime import date
from hashlib import sha256
from io import BytesIO
from pathlib import Path

from PIL import Image
from sqlalchemy import select

from ..models import DriverLicence
from ..security.images import protected_png
from ..security.privacy import PrivacyError, token

OCR_SCRIPT = Path(__file__).with_name("vision_ocr.py")
TOKEN_KEY = secrets.token_bytes(32)
MIN_CONFIDENCE = 0.8
TEXT_REGION = (0, 80, 560, 275)


def evidence_records(db, review_id):
    return db.execute(select(DriverLicence.id, DriverLicence.slot, DriverLicence.fingerprint)
                      .where(DriverLicence.review_id == review_id)
                      .order_by(DriverLicence.slot, DriverLicence.id)).all()


def load_document(db, review_id, document_id):
    """Return only a document that belongs to this authorised review."""
    item = db.get(DriverLicence, document_id)
    if not item or item.review_id != review_id:
        raise PermissionError
    if len(item.image) > 2_000_000 or sha256(item.image).hexdigest() != item.fingerprint:
        raise PrivacyError()
    return item.image, item.fingerprint


def preview(document):
    raw, fingerprint = document
    return protected_png(raw, reviewed={fingerprint: "licence-v2"})


def recognize(text_crop):
    """Call the local OCR process with an image crop, never a user-provided path."""
    try:
        # Use the locked environment and send no application credentials to OCR.
        result = subprocess.run([sys.executable, "-I", str(OCR_SCRIPT)], input=text_crop,
                                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                check=True, timeout=5, env={})
        if len(result.stdout) > 16384:
            return None
        lines = json.loads(result.stdout)
    except (OSError, ValueError, subprocess.SubprocessError):
        return None
    return lines if isinstance(lines, list) else None


def evaluate(document):
    """Read reviewed printed fields locally and discard OCR text before returning."""
    raw, _ = document
    # Validate the trusted synthetic layout before decoding the restricted crop.
    preview(document)
    with Image.open(BytesIO(raw), formats=["PNG"]) as image:
        crop = BytesIO()
        image.crop(TEXT_REGION).save(crop, format="PNG")
    lines = recognize(crop.getvalue())
    if lines is None:
        return {"status": "ocr_unavailable"}

    identifiers, expiries = [], []
    for line in lines:
        if not isinstance(line, dict) or type(line.get("confidence")) not in (int, float):
            continue
        confidence = line["confidence"]
        if not MIN_CONFIDENCE <= confidence <= 1 or not isinstance(line.get("text"), str):
            continue
        text = line["text"].strip().upper()
        identity = re.fullmatch(r"LICENCE\s*:\s*(DEMO[A-Z0-9]{4,20})", text)
        expiry = re.fullmatch(r"EXPIRES\s*:\s*(\d{4}-\d{2}-\d{2})", text)
        if identity:
            identifiers.append(identity[1])
        if expiry:
            expiries.append(expiry[1])
    # Multiple plausible readings are ambiguous. Never guess the missing field.
    if len(identifiers) != 1 or len(expiries) != 1:
        return {"status": "unreadable"}
    try:
        day = date.fromisoformat(expiries[0])
    except ValueError:
        return {"status": "unreadable"}
    return {"status": "readable", "licence_token": token("licence", identifiers[0], TOKEN_KEY),
            "expiry": day.isoformat()}
