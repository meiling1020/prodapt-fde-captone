"""Optional operational region filter. Existing grants and ownership always apply."""

from typing import Literal

from fastapi import Header, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import ActionProposal, ReportOriginal, StoredTrip, Ticket
from ..services.evidence.geography import registered_city
from .access import current_account

Region = Literal["Bengaluru", "NYC", "Unknown"]


def includes_licence_reviews(region: Region | None) -> bool:
    # Compliance assignments have no city association.
    return region in (None, "Unknown")


def ticket_scope(db, column=Ticket.id):
    """Select before pagination. A missing or fixture trip belongs to neither city."""
    region = db.info.get("region")
    if not region:
        return True
    city = registered_city(StoredTrip.provenance).correlate(StoredTrip).scalar_subquery()
    linked = (select(ReportOriginal.ticket_id).join(StoredTrip, StoredTrip.id == ReportOriginal.trip_id)
              .where(city.in_(("Bengaluru", "NYC")) if region == "Unknown" else city == region)
              .correlate(None))
    return column.not_in(linked) if region == "Unknown" else column.in_(linked)


def check_ticket(db, ticket_id):
    if db.info.get("region") and not db.scalar(
        select(Ticket.id).where(Ticket.id == ticket_id, ticket_scope(db))
    ):
        raise HTTPException(404, "Record unavailable")


def select_region(request: Request, x_ridedesk_region: Region | None = Header(None)):
    """Check URL references even on endpoints that open independent worker sessions."""
    request.state.region = x_ridedesk_region
    ticket_id = request.path_params.get("ticket_id")
    if x_ridedesk_region and ticket_id:
        with Session(request.app.state.engine, info={"region": x_ridedesk_region}) as db:
            current_account(request, db)
            check_ticket(db, ticket_id)


def check_action(db, action_id):
    if db.info.get("region") and not db.scalar(select(ActionProposal.id).where(
        ActionProposal.id == str(action_id), ticket_scope(db, ActionProposal.ticket_id)
    )):
        raise HTTPException(404, "record_unavailable")
