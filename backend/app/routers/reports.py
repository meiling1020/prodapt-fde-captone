"""Simulated Rider intake. The caller gets a receipt without a Rider session."""

import logging
from datetime import datetime, timezone
from time import monotonic
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from pydantic import BaseModel, ConfigDict
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from ..database import get_db
from ..security.access import current_account, permissions
from ..services.intake import (
    SAMPLES, IntakeUnavailable, ReplayConflict, RiderReport, record_report, sample_id,
)
from .auth import require_same_origin

router = APIRouter()
logger = logging.getLogger(__name__)


class SampleChoice(BaseModel):
    """Only named demo samples can be loaded. No client file paths are accepted."""
    model_config = ConfigDict(extra="forbid")
    fixture: Literal["TKT-101", "TKT-202"]


@router.post("/reports", dependencies=[Depends(require_same_origin)])
def submit_report(
    request: Request, body: RiderReport | SampleChoice, db: Session = Depends(get_db),
    idempotency_key: UUID | None = Header(default=None),
):
    """Use the same checks for a saved example and a form submission."""
    # Start the clock after input validation. Never trust the Rider's timestamp.
    started = monotonic()
    validated_at = datetime.now(timezone.utc)
    replay_key = None
    report = SAMPLES[body.fixture] if isinstance(body, SampleChoice) else body
    try:
        # Exiting this block commits all records or rolls them all back.
        with db.begin():
            # Only the fixed examples can run without an operator session.
            if sample_id(report) is None:
                operator = current_account(request, db)
                if "support" not in permissions(operator):
                    raise HTTPException(403, "Access denied")
                if idempotency_key:
                    replay_key = f"{operator.id}/{idempotency_key}"
            ticket_id, message, deadline = record_report(
                db, report, validated_at=validated_at, replay_key=replay_key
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
    return {"ticket_id": ticket_id, "message": message}
