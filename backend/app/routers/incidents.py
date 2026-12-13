"""Protected payment evidence for an incident in the local Support workbench."""

import os

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Account, Role
from ..security.access import current_account, permissions
from ..services.incidents import correlate
from ..services.payments import reconcile

router = APIRouter()


@router.get("/incidents/{incident_id}/payments")
def incident_payments(incident_id: str, account: Account = Depends(current_account),
                      db: Session = Depends(get_db)):
    # Admin incident assignments are not available yet. Fail closed for those users.
    if account.role != Role.SUPPORT or "support" not in permissions(account):
        raise HTTPException(403, "Access denied")
    key = os.environ.get("COPILOT_PAYMENT_TOKEN_KEY", "").encode()
    if len(key) < 32:
        raise HTTPException(503, "Payment evidence unavailable")
    # The caller cannot widen the incident window or select arbitrary trips.
    incident = next((item for item in correlate(db)
                     if item.incident_id == incident_id and item.service == "payments"), None)
    if not incident:
        raise HTTPException(404, "Record unavailable")
    result = reconcile(db, key, incident)
    db.commit()  # Keep the same opaque rider alias on the next authorised read.
    return result
