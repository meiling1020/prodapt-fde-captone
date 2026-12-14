"""Driver self-service reads from the published trip and earnings records."""

from decimal import Decimal
from typing import NoReturn

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import AccessAudit, Account, DriverEarning, SourceEvent, StoredTrip
from ..security.access import current_account, permissions
from ..services.evidence.geography import coarse_zone, trip_city
from ..services.operations.ingest import now

router = APIRouter(prefix="/driver")


def deny(db: Session, account: Account, resource: str, *, ownership: bool = False) -> NoReturn:
    # Record the actor and reason only. The requested reference could be private or untrusted.
    db.add(AccessAudit(actor_id=account.id, event="access_denied", resource=resource,
                       reason="ownership_check_failed" if ownership else "permission_required",
                       occurred_at=now().isoformat()))
    db.commit()
    if ownership:
        raise HTTPException(404, "Record unavailable.")
    raise HTTPException(403, "Access denied")


def owned_trips(account: Account):
    # Apply ownership and publication filters in SQLite for both list and detail reads.
    return (StoredTrip.driver_id == account.id, SourceEvent.source == "trips",
            SourceEvent.processed_at.is_not(None))


def trip_summary(db: Session, trip: StoredTrip):
    city = trip_city(db, trip.provenance)
    # Build a fresh projection to keep rider IDs, raw evidence and fares out of the response.
    return {"trip_id": trip.id,
            "pickup_zone": coarse_zone(db, city, trip.pickup_zone),
            "dropoff_zone": coarse_zone(db, city, trip.dropoff_zone),
            "pickup_time": trip.pickup_time, "dropoff_time": trip.dropoff_time}


def earnings_for(account: Account):
    return (select(DriverEarning).join(StoredTrip, DriverEarning.trip_id == StoredTrip.id)
            .join(SourceEvent, StoredTrip.id == SourceEvent.reference)
            .where(*owned_trips(account)))


def earning_summary(earning: DriverEarning):
    return {"earning_id": earning.id, "trip_id": earning.trip_id,
            "amount": format(Decimal(earning.amount_minor).scaleb(-2), ".2f"),
            "currency": earning.currency}


@router.get("/trips")
def trips(db: Session = Depends(get_db), account: Account = Depends(current_account)):
    if "own_trips" not in permissions(account):
        deny(db, account, "driver_trip")
    records = db.scalars(select(StoredTrip).join(SourceEvent, StoredTrip.id == SourceEvent.reference)
                         .where(*owned_trips(account)).order_by(StoredTrip.id))
    return {"trips": [trip_summary(db, trip) for trip in records]}


@router.get("/trips/{trip_id}")
def trip(trip_id: str, db: Session = Depends(get_db), account: Account = Depends(current_account)):
    if "own_trips" not in permissions(account):
        deny(db, account, "driver_trip")
    row = db.scalar(select(StoredTrip).join(SourceEvent, StoredTrip.id == SourceEvent.reference)
                    .where(*owned_trips(account), StoredTrip.id == trip_id))
    if row is None:
        deny(db, account, "driver_trip", ownership=True)
    return trip_summary(db, row)


@router.get("/earnings")
def earnings(db: Session = Depends(get_db), account: Account = Depends(current_account)):
    if "own_earnings" not in permissions(account):
        deny(db, account, "driver_earning")
    records = db.scalars(earnings_for(account).order_by(DriverEarning.id))
    return {"earnings": [earning_summary(earning) for earning in records]}


@router.get("/earnings/{earning_id}")
def earning(earning_id: str, db: Session = Depends(get_db), account: Account = Depends(current_account)):
    if "own_earnings" not in permissions(account):
        deny(db, account, "driver_earning")
    row = db.scalar(earnings_for(account).where(DriverEarning.id == earning_id))
    if row is None:
        deny(db, account, "driver_earning", ownership=True)
    return earning_summary(row)
