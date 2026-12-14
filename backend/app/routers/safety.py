"""Restricted queue for assigned reviewers and cases awaiting assignment."""

from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..agents.safety import review
from ..database import get_db
from ..models import Account, Ticket, ReportOriginal, Role, SafetyAdvisory, SafetyQueueItem
from ..security.access import COOKIE, current_account, permissions
from ..services.triage import POLICY, deadline_for, policy_steps

router = APIRouter()


def safety_admin(account: Account = Depends(current_account)) -> Account:
    if account.role != Role.ADMIN or "safety_team" not in permissions(account):
        raise HTTPException(403, "Access denied")
    return account


@router.get("/safety")
def safety_queue(account: Account = Depends(safety_admin), db: Session = Depends(get_db)):
    """Show urgent cases first. A read never acknowledges or changes a case."""
    # Select only the missing-trip flag from the original, never the complaint.
    rows = db.execute(
        select(SafetyQueueItem, ReportOriginal.needs_trip_follow_up, Ticket, SafetyAdvisory.status)
        .join(Ticket, SafetyQueueItem.ticket_id == Ticket.id)
        .join(ReportOriginal, ReportOriginal.ticket_id == Ticket.id)
        .outerjoin(SafetyAdvisory, SafetyAdvisory.ticket_id == Ticket.id)
        .where(Ticket.access_label == "safety", (Ticket.assigned_to == account.id) | Ticket.assigned_to.is_(None))
        .order_by((SafetyQueueItem.severity == "S1").desc().nulls_last(),
                  SafetyQueueItem.queue_deadline.asc().nulls_last(), SafetyQueueItem.validated_at)
    )
    items = []
    for item, missing_trip, ticket, advisory in rows:
        owner = ticket.assigned_to
        target = deadline_for(datetime.fromisoformat(item.validated_at), item.severity, review=True)
        related = db.get(Ticket, item.follow_up_ticket_id) if item.follow_up_ticket_id else None
        items.append({
            "ticket_id": item.ticket_id, "severity": item.severity,
            "title": ticket.title, "status": ticket.status, "created_at": ticket.created_at,
            "reason": "needs_review" if item.reason == "advisory_review" and owner != account.id else item.reason,
            "validated_at": item.validated_at, "queue_received_at": item.queue_received_at,
            "queue_deadline": item.queue_deadline, "review_target": target.isoformat() if target else None,
            "human_acknowledged_at": item.human_acknowledged_at, "needs_trip_follow_up": missing_trip,
            "assigned_to_me": owner == account.id,
            "follow_up_ticket_id": related.id if related and related.access_label == "safety"
            and related.assigned_to == account.id else None,
            "advisory": advisory if owner == account.id and advisory in ("flagged", "unavailable") else None,
            "policy": POLICY, "next_15_minutes": policy_steps(item.severity, missing_trip, bool(owner)),
        })
    return {"items": items}


@router.get("/safety/{ticket_id}/guidance", dependencies=[Depends(safety_admin)])
async def safety_guidance(ticket_id: str, request: Request):
    """Use the optional MCP review without making the queue itself depend on it."""
    return await review(request.app.state.engine, request.cookies[COOKIE], ticket_id)
