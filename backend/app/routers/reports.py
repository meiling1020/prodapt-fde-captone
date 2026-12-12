"""Simulated Rider intake. The caller gets a receipt without a Rider session."""

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from ..database import get_db
from ..security.access import current_account, permissions
from ..services.intake import SAMPLES, IntakeUnavailable, RiderReport, record_report, sample_id
from .auth import require_same_origin

router = APIRouter()


class SampleChoice(BaseModel):
    """Only named demo samples can be loaded. No client file paths are accepted."""
    model_config = ConfigDict(extra="forbid")
    fixture: Literal["C-101", "C-202"]


@router.post("/reports", dependencies=[Depends(require_same_origin)])
def submit_report(request: Request, body: RiderReport | SampleChoice, db: Session = Depends(get_db)):
    """Use the same checks for a saved example and a form submission."""
    report = SAMPLES[body.fixture] if isinstance(body, SampleChoice) else body
    try:
        # Exiting this block commits all three records or rolls them all back.
        with db.begin():
            # Only the fixed examples can run without an operator session.
            if sample_id(report) is None:
                operator = current_account(request, db)
                if "support" not in permissions(operator):
                    raise HTTPException(403, "Access denied")
            case_id, message = record_report(db, report)
    except (IntakeUnavailable, SQLAlchemyError):
        raise HTTPException(503, "Report intake unavailable") from None

    # Never return internal routing, the original complaint or a login credential.
    return {"case_id": case_id, "message": message}
