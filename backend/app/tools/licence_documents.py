"""Load, mask and read digest-bound synthetic driver licences."""

import json
import re
import secrets
import subprocess
import sys
from datetime import date
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from typing import NamedTuple

from PIL import Image, ImageDraw, ImageFont
from sqlalchemy import select

from ..models import DriverLicence, DriverReview
from ..security.images import protected_png
from ..security.privacy import PrivacyError, token

OCR_SCRIPT = Path(__file__).with_name("liteparse_ocr.py")
TOKEN_KEY = secrets.token_bytes(32)
OCR_MODEL_DIR = Path(__file__).resolve().parents[3] / ".runtime" / "liteparse-models"
TEXT_REGION = (0, 80, 560, 275)
SYNTHETIC_LICENCE_VERSION = "synthetic-licence-v3"
LEGACY_LICENCE_VERSION = "synthetic-licence-v2"
SUPPORTED_LICENCE_VERSIONS = (LEGACY_LICENCE_VERSION, SYNTHETIC_LICENCE_VERSION)
SAMPLE_SIZE = (1440, 960)
SAMPLE_ID_REGION = (525, 312, 925, 378)
SAMPLE_EXPIRY_REGION = (525, 619, 925, 690)


class LicenceDocument(NamedTuple):
    image: bytes
    fingerprint: str
    version: str


def evidence_records(db, review_id):
    return db.execute(select(DriverLicence.id, DriverLicence.slot, DriverLicence.fingerprint)
                      .where(DriverLicence.review_id == review_id)
                      .order_by(DriverLicence.slot, DriverLicence.id)).all()


def load_document(db, review_id, document_id):
    """Return only a document that belongs to this authorised review."""
    item = db.get(DriverLicence, document_id)
    review = db.get(DriverReview, review_id)
    if not item or item.review_id != review_id or not review:
        raise PermissionError
    if (review.evidence_version not in SUPPORTED_LICENCE_VERSIONS
            or len(item.image) > 2_000_000 or sha256(item.image).hexdigest() != item.fingerprint):
        raise PrivacyError()
    return LicenceDocument(item.image, item.fingerprint, review.evidence_version)


def decode(document: LicenceDocument) -> Image.Image:
    if document.version not in SUPPORTED_LICENCE_VERSIONS or len(document.image) > 2_000_000:
        raise PrivacyError()
    if sha256(document.image).hexdigest() != document.fingerprint:
        raise PrivacyError()
    image_format, size = ("PNG", (800, 320)) if document.version == LEGACY_LICENCE_VERSION else ("JPEG", SAMPLE_SIZE)
    try:
        with Image.open(BytesIO(document.image), formats=[image_format]) as source:
            if source.mode != "RGB" or source.size != size or source.getexif().get(274, 1) != 1:
                raise PrivacyError()
            # Copy pixels onto a new canvas to leave source metadata behind.
            clean = Image.new("RGB", size)
            clean.paste(source)
            return clean
    except (OSError, ValueError, Image.DecompressionBombError):
        raise PrivacyError() from None


def png_bytes(image: Image.Image) -> bytes:
    with BytesIO() as output:
        image.save(output, format="PNG")
        return output.getvalue()


def preview(document: LicenceDocument) -> bytes:
    if document.version == LEGACY_LICENCE_VERSION:
        return protected_png(document.image, reviewed={document.fingerprint: "licence-v2"})
    with decode(document) as source:
        size = source.size
    # The photographed cards can tilt. Use a fixed placeholder with no source pixels.
    with Image.new("RGB", size, "#e8eff2") as masked:
        draw = ImageDraw.Draw(masked)
        draw.rounded_rectangle((155, 145, 1285, 815), radius=36, fill="#fcfbf8")
        draw.rounded_rectangle((180, 165, 1260, 265), radius=24, fill="#45374e")
        draw.rectangle((220, 325, 480, 660), fill="#dae4e8")
        draw.text((220, 210), "RideDesk synthetic licence", fill="white", font=ImageFont.load_default(size=36),
                  anchor="lm")
        draw.text((350, 490), "Photo hidden", fill="#2f4958", font=ImageFont.load_default(size=24), anchor="mm")
        draw.text((550, 490), "Licence details masked", fill="#2f4958", font=ImageFont.load_default(size=32), anchor="lm")
        return png_bytes(masked)


def revealed_png(document: LicenceDocument) -> bytes:
    with decode(document) as source:
        return png_bytes(source)


def ocr_input(document: LicenceDocument) -> bytes:
    with decode(document) as source:
        if document.version == LEGACY_LICENCE_VERSION:
            return png_bytes(source.crop(TEXT_REGION))
        # Send only the ID and expiry value bands to OCR. Exclude the name and portrait.
        with Image.new("RGB", (460, 164), "white") as crop:
            crop.paste(source.crop(SAMPLE_ID_REGION), (30, 8))
            crop.paste(source.crop(SAMPLE_EXPIRY_REGION), (30, 86))
            return png_bytes(crop)


def recognize(text_crop):
    """Call the local OCR process with an image crop, never a user-provided path."""
    try:
        # Use the locked environment and send no application credentials to OCR.
        result = subprocess.run([sys.executable, "-I", str(OCR_SCRIPT)], input=text_crop,
                                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                check=True, timeout=10,
                                env={"LITEPARSE_MODEL_DIR": str(OCR_MODEL_DIR)})
        if len(result.stdout) > 16384:
            return None
        lines = json.loads(result.stdout)
    except (OSError, ValueError, subprocess.SubprocessError):
        return None
    return lines if isinstance(lines, list) else None


def read_fields(document: LicenceDocument):
    """Read the two approved synthetic fields inside restricted processing."""
    lines = recognize(ocr_input(document))
    if lines is None:
        return {"status": "ocr_unavailable"}

    identifiers, expiries = [], []
    for line in lines:
        if not isinstance(line, str):
            continue
        # Markdown may join several printed fields on one line. Split only at known labels.
        text = re.sub(r"^#{1,6}\s+", "", line.strip()).replace("**", "").upper()
        if document.version == SYNTHETIC_LICENCE_VERSION:
            # The two isolated values may appear on one Markdown line.
            for value in text.split():
                if re.fullmatch(r"TEST-RD-[0-9]{3}", value):
                    identifiers.append(value)
                elif re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
                    expiries.append(value)
            continue
        for field in re.split(r"\s+(?=(?:LICENCE|EXPIRES)\s*:)", text):
            identity = re.fullmatch(r"LICENCE\s*:\s*(DEMO[A-Z0-9]{4,20})", field.strip())
            expiry = re.fullmatch(r"EXPIRES\s*:\s*(\d{4}-\d{2}-\d{2})", field.strip())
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
    return {"status": "readable", "identifier": identifiers[0], "expiry": day.isoformat()}


def evaluate(document):
    """Keep the clear identifier out of MCP and agent results."""
    fields = read_fields(document)
    if fields["status"] == "readable":
        fields["licence_token"] = token("licence", fields.pop("identifier"), TOKEN_KEY)
    return fields
