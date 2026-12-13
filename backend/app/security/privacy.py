"""Local privacy boundary for approved, already-authorised reads."""

import hmac
import re
from uuid import uuid4

from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.orm import Session

from ..contracts import Trip
from ..models import RiderAlias


def rider_alias(db: Session, reference: str) -> str:
    """Reuse the same opaque alias when a rider submits another report."""
    # The first insert wins even if two reports arrive for this rider at once.
    db.execute(
        insert(RiderAlias)
        .values(reference=reference, alias=f"RIDER-{uuid4().hex}")
        .on_conflict_do_nothing(index_elements=["reference"])
    )
    return db.get(RiderAlias, reference).alias


class PrivacyError(ValueError):
    """Expose one safe failure message, never the rejected input."""

    def __init__(self):
        super().__init__("Protected output unavailable")


def token(kind: str, reference: str, key: bytes) -> str:
    """Use a trusted local key so short IDs cannot be guessed from a plain hash."""
    if (kind not in ("driver", "contact", "licence", "registration", "payment")
            or not isinstance(reference, str) or not reference.strip()
            or not isinstance(key, bytes) or len(key) < 32):
        raise PrivacyError()
    # The same value in two fields must not create a cross-field link.
    message = (kind + ":" + reference.strip()).encode()
    return kind.upper() + "-" + hmac.digest(key, message, "sha256").hex()[:32]


def coarse_zone(city: str, value: str) -> str | None:
    # TLC zones 264 and 265 have no known area. Keep free text and coordinates out.
    codes = {"Bengaluru": {"A", "B"}, "Demo": {"DEMO-A", "DEMO-B"}}
    if city == "NYC":
        return value if re.fullmatch(r"[1-9][0-9]{0,2}", value) and int(value) <= 263 else None
    return value if value in codes.get(city, ()) else None


def protected_trip(db: Session, trip: Trip, key: bytes) -> dict:
    """Build a new projection so new source columns cannot silently flow downstream."""
    city = "Bengaluru" if trip.provenance == "synthetic:Bengaluru:v1" else "NYC"
    if not coarse_zone(city, trip.pickup_zone) or not coarse_zone(city, trip.dropoff_zone):
        raise PrivacyError()
    return {
        "driver": token("driver", trip.driver_id, key),
        "rider": rider_alias(db, trip.rider_id),
        "pickup_zone": trip.pickup_zone,
        "dropoff_zone": trip.dropoff_zone,
    }


FARE_SUMMARY = "Cover verified detour overcharges after prior corrections, up to the refundable balance."

# Only reviewed local clauses can be quoted verbatim. Arbitrary OCR, chat and
# retrieved passages are never interpolated into a tool instruction.
APPROVED_CLAUSES = frozenset({
    FARE_SUMMARY,
    "Deduct earlier corrections from a verified overcharge.",
    "Check distinct settled transactions before proposing a refund.",
    "Route immediate danger to the restricted queue within 60 seconds.",
    "Refer a changed licence identifier for human verification.",
    "Use masked contact details for lost item follow-up.",
})
TOPICS = {
    "fare": r"\b(fare|overcharged|detour)\b",
    "payment": r"\b(payment|charged twice|double charge)\b",
    "lost_item": r"\b(lost item|left behind)\b",
    "safety": r"\b(safety|danger|trapped)\b",
    "licence": r"\b(licence|license)\b",
}


def protected_text(text: str, *, clause: bool = False) -> str:
    """Return reviewed wording or a fixed topic. No arbitrary prose leaves here."""
    if not isinstance(text, str) or not text.strip() or len(text) > 4096:
        raise PrivacyError()
    if clause:
        if text not in APPROVED_CLAUSES:
            raise PrivacyError()
        return text
    # A topic is a hint only. It cannot trigger a tool call or change routing.
    matches = [name for name, pattern in TOPICS.items() if re.search(pattern, text, re.I)]
    if len(matches) != 1:
        raise PrivacyError()
    return matches[0]


def protected_payload(text: str, metadata: dict, *, destination: str, clause: bool = False) -> dict:
    """Project a scoped result into the fields allowed for one destination."""
    if not isinstance(metadata, dict):
        raise PrivacyError()
    label = metadata.get("access_label")
    if label not in ("support", "safety", "compliance"):
        raise PrivacyError()
    # Logs, traces and errors need no payload, narrative, identity or location.
    if destination == "telemetry":
        return {"event": "protected_result"}
    if destination not in ("model_input", "model_output", "embedding", "vector"):
        raise PrivacyError()
    if destination in ("embedding", "vector") and label != "support":
        raise PrivacyError()

    # Do not copy nested metadata, saved places, file paths or source identifiers.
    result = {"access_label": label, "text": protected_text(text, clause=clause)}
    if "city" in metadata:
        if metadata["city"] not in ("NYC", "Bengaluru"):
            raise PrivacyError()
        result["city"] = metadata["city"]
    return result
