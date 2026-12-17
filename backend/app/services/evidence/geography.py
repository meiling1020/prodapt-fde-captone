"""Seed and read the zone catalogue used for coarse location display."""

import json
import re

from sqlalchemy import func, select
from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.orm import Session

from ...models import ServiceZone, TripSource
from ...settings import SAMPLE_DIR

CATALOGUE = json.loads((SAMPLE_DIR / "geography.json").read_text(encoding="utf-8"))


def seed_geography(db: Session) -> dict[str, tuple[float, float]]:
    """Load bundled reference data and return the synthetic anchors needed by offline import."""
    zones = [{"city": city, "code": code} for city, codes in CATALOGUE["zones"].items() for code in codes]
    if any(not re.fullmatch(r"[A-Za-z0-9]+(?:-[A-Za-z0-9]+)*", row["code"]) for row in zones):
        raise ValueError("Invalid coarse zone catalogue")
    db.execute(insert(ServiceZone).on_conflict_do_nothing(), zones)
    db.execute(insert(TripSource).on_conflict_do_nothing(), CATALOGUE["trip_sources"])
    return {code: tuple(point) for code, point in CATALOGUE["synthetic_anchors"].items()}


def registered_city(provenance):
    # Exact keys win. Prefix matches are literal, so underscores cannot act as wildcards.
    return select(TripSource.city).where(
        (TripSource.provenance == provenance) |
        (TripSource.prefix.is_(True) & (func.substr(provenance, 1, func.length(TripSource.provenance))
                                       == TripSource.provenance))
    ).order_by(TripSource.prefix, func.length(TripSource.provenance).desc()).limit(1)


def trip_city(db: Session, provenance: str) -> str | None:
    return db.scalar(registered_city(provenance))


def coarse_zone(db: Session, city: str | None, value: str) -> str | None:
    # Only return approved labels for registered zones.
    zone = db.get(ServiceZone, (city, value)) if city else None
    return zone.code if zone else None
