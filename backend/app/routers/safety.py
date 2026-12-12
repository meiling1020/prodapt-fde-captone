"""Restricted queue for assigned reviewers and cases awaiting assignment."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Account, Case, ReportOriginal, Role, SafetyQueueItem
from ..security.access import current_account, permissions

router = APIRouter()


@router.get("/safety")
def safety_queue(account: Account = Depends(current_account), db: Session = Depends(get_db)):
    """Show urgent cases first. A read never acknowledges or changes a case."""
    if account.role != Role.ADMIN or "safety_team" not in permissions(account):
        raise HTTPException(403, "Access denied")

    # Select only the missing-trip flag from the original, never the complaint.
    rows = db.execute(
        select(SafetyQueueItem, ReportOriginal.needs_trip_follow_up, Case.assigned_to)
        .join(Case, SafetyQueueItem.case_id == Case.id)
        .join(ReportOriginal, ReportOriginal.case_id == Case.id)
        .where(Case.access_label == "safety", (Case.assigned_to == account.id) | Case.assigned_to.is_(None))
        .order_by(SafetyQueueItem.queue_deadline.asc().nulls_last(), SafetyQueueItem.validated_at)
    )
    items = []
    for item, missing_trip, owner in rows:
        # Local instructions remain available even if optional guidance is offline.
        actions = ["Start urgent safety review immediately." if item.severity == "S1"
                   else "Review promptly to determine severity.",
                   "Record human acknowledgement separately."]
        if owner is None:
            actions.append("Assignment pending. Alert the safety lead.")
        if missing_trip:
            actions.append("Follow up on the missing trip reference without delaying review.")
        items.append({
            "case_id": item.case_id, "severity": item.severity, "reason": item.reason,
            "validated_at": item.validated_at, "queue_received_at": item.queue_received_at,
            "queue_deadline": item.queue_deadline, "human_acknowledged_at": item.human_acknowledged_at,
            "needs_trip_follow_up": missing_trip, "policy": "DEMO-SAFETY-v1 §1",
            "next_15_minutes": actions,
        })
    return {"items": items}
