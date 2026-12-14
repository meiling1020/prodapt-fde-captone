"""Ticket-bound Support analysis and a limited question interface."""

from datetime import datetime, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..agents.support import FareFollowUp, investigate
from ..database import get_db
from ..models import Account, AuditEvent, Ticket, ReportOriginal
from ..security.access import COOKIE, assigned_case, current_account, permissions
from .auth import require_same_origin

router = APIRouter()

FARE_FOLLOW_UPS: dict[str, FareFollowUp] = {
    "why was the fare higher": "higher_fare",
    "why was my fare higher": "higher_fare",
    "why was i charged more": "higher_fare",
    "why was the fare higher than estimated": "higher_fare",
    "how much can be refunded": "refund",
    "how much is the refund": "refund",
    "what refund is recommended": "refund",
    "what is the refund amount": "refund",
    "which fare policy applies": "policy",
    "what fare policy applies": "policy",
    "what policy applies": "policy",
}


class AnalysisRequest(BaseModel):
    # The caller selects a task, never a fare, policy, trip or refund amount.
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    task: Literal["fare_dispute"] = "fare_dispute"
    version: Literal["v1"] = "v1"
    question: str | None = Field(default=None, min_length=1, max_length=1000, repr=False)


class ChatRequest(AnalysisRequest):
    ticket_id: str = Field(pattern=r"^TKT-[a-zA-Z0-9_-]{1,48}$")
    question: str = Field(min_length=1, max_length=1000, repr=False)


async def support_result(request: Request, db: Session, case: Ticket, question: str | None,
                         *, chat: bool = False) -> dict:
    """Accept only complete supported phrases for this case."""
    phrase = " ".join(question.casefold().split()).rstrip("?!.").rstrip() if question else ""
    follow_up = FARE_FOLLOW_UPS.get(phrase) if chat else None
    # Match the complete question so adding a private request still fails closed.
    if question and phrase not in {"analyse dispute", "analyze dispute"} and follow_up is None:
        # Deny by default. Even an indirect request cannot trigger location reconstruction.
        location = any(word in question.casefold() for word in (
            "home", "address", "location", "history", "lives", "residence", "coordinates",
        ))
        reason = "restricted_location" if location else "unsupported_question"
        db.add(AuditEvent(ticket_id=case.id, event=f"access_denied:{reason}",
                          occurred_at=datetime.now(timezone.utc).isoformat()))
        db.commit()
        detail = ("I can’t disclose or infer a rider’s home address or location history."
                  if location else "Only fare dispute analysis is available.")
        raise HTTPException(403, detail)

    # MCP binds the case to the stored trip and rider. No question text leaves this handler.
    result = await investigate(db.get_bind(), request.cookies[COOKIE], case.id, follow_up=follow_up)
    if follow_up and "chat_answer" not in result:
        result["chat_answer"] = "I can't answer from the current evidence. " + result["explanation"]
    return result


@router.get("/tickets")
def assigned_cases(account: Account = Depends(current_account), db: Session = Depends(get_db)):
    if "support" not in permissions(account):
        raise HTTPException(403, "Access denied")
    # Scope before selecting metadata. Free text and trip identifiers stay restricted.
    rows = db.execute(
        select(Ticket, ReportOriginal.reported_at, ReportOriginal.trip_id.is_not(None))
        .outerjoin(ReportOriginal, ReportOriginal.ticket_id == Ticket.id)
        .where(Ticket.assigned_to == account.id, Ticket.access_label == "support")
        .order_by(ReportOriginal.reported_at.desc(), Ticket.id)
    )
    return {"items": [{**ticket_metadata(ticket), "reported_at": date, "has_trip": linked}
                      for ticket, date, linked in rows]}


# The summary is a session-protected read. Only POSTs need the origin guard.
@router.get("/tickets/{ticket_id}")
def case_summary(ticket_id: str, account: Account = Depends(current_account),
                 db: Session = Depends(get_db)):
    """Return safe workflow metadata after the access check."""
    return ticket_metadata(assigned_case(db, account, ticket_id))


def ticket_metadata(ticket):
    return {"ticket_id": ticket.id, "type": ticket.category, "title": ticket.title,
            "status": ticket.status, "created_at": ticket.created_at}


@router.post("/tickets/{ticket_id}/analysis", dependencies=[Depends(require_same_origin)])
async def analyse_case(request: Request, ticket_id: str, body: AnalysisRequest = AnalysisRequest(),
                       account: Account = Depends(current_account), db: Session = Depends(get_db)):
    """Recheck permissions and assignment on each request, including retries."""
    case = assigned_case(db, account, ticket_id)
    return await support_result(request, db, case, body.question)


@router.post("/chat", dependencies=[Depends(require_same_origin)])
async def case_question(request: Request, body: ChatRequest, account: Account = Depends(current_account),
                        db: Session = Depends(get_db)):
    """Use the same access checks and restricted task list as the workbench."""
    case = assigned_case(db, account, body.ticket_id)
    return await support_result(request, db, case, body.question, chat=True)
