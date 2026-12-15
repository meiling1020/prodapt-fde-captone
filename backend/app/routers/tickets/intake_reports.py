"""Authenticated Rider intake and Support-operated fixtures."""

import logging
from datetime import datetime, timezone
from time import monotonic
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from pydantic import BaseModel, ConfigDict
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from ...database import get_db
from ...models import SourceEvent
from ...security.access import current_account, permissions
from ...services.tickets.intake import (
    SAMPLES, IntakeUnavailable, ReplayConflict, ReportForm, RiderReport, record_report, sample_id,
)
from ..auth import require_same_origin

router = APIRouter()
logger = logging.getLogger(__name__)


class SampleChoice(BaseModel):
    """Only named demo samples can be loaded. No client file paths are accepted."""
    model_config = ConfigDict(extra="forbid")
    fixture: Literal["TKT-101", "TKT-202"]


@router.post("/reports", dependencies=[Depends(require_same_origin)])
def submit_report(
    request: Request, body: RiderReport | ReportForm | SampleChoice, db: Session = Depends(get_db),
    idempotency_key: UUID | None = Header(default=None),
):
    """Use the same checks for a saved example and a form submission."""
    # Start the clock after input validation. Never trust the Rider's timestamp.
    started = monotonic()
    validated_at = datetime.now(timezone.utc)
    replay_key = None
    trip_unlinked = False
    try:
        # Exiting this block commits all records or rolls them all back.
        with db.begin():
            actor = current_account(request, db)
            grants = permissions(actor)
            rider_submission = "report_issue" in grants
            if rider_submission and not isinstance(body, (RiderReport, SampleChoice)):
                fields = body.model_dump()
                if body.trip_id:
                    trip = db.get(SourceEvent, ("trips", body.trip_id))
                    # An unknown or foreign trip must not expose evidence or delay urgent intake.
                    trip_unlinked = not (trip and trip.processed_at and trip.trip_id == body.trip_id
                                         and trip.payload.get("rider_id") == actor.id)
                    if trip_unlinked:
                        fields["trip_id"] = None
                report = RiderReport(rider_id=actor.id, **fields)
            elif "support" in grants and isinstance(body, (RiderReport, SampleChoice)):
                report = SAMPLES[body.fixture] if isinstance(body, SampleChoice) else body
            else:
                raise HTTPException(403, "Access denied")
            if idempotency_key and (rider_submission or sample_id(report) is None):
                # Retry keys are unique to the signed-in submitter.
                replay_key = f"{actor.id}/{idempotency_key}"
            ticket_id, message, deadline = record_report(
                db, report, validated_at=validated_at, replay_key=replay_key,
                allow_sample_replay=not rider_submission,
                verified_rider_trip=rider_submission and report.trip_id is not None,
            )
    except ReplayConflict:
        raise HTTPException(409, "Report key already used") from None
    except (IntakeUnavailable, SQLAlchemyError):
        logger.error("Report intake failed. Retry from the original source.")
        raise HTTPException(503, "Report intake unavailable") from None

    # Measure through commit, including the SQLite write wait. Log timings only.
    if deadline:
        elapsed = monotonic() - started
        late = elapsed > 60 or datetime.now(timezone.utc) > deadline
        logger.log(logging.ERROR if late else logging.INFO,
                   "S1 validation_ms=%.3f durable_ms=%.3f deadline_missed=%s",
                   (started - request.state.ingress) * 1000, elapsed * 1000, late)

    # Never return internal routing, the original complaint or a login credential.
    if trip_unlinked:
        message += " We could not link the trip reference. The reviewer can follow up."
    return {"ticket_id": ticket_id, "message": message}
