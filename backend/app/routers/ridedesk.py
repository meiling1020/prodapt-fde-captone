"""One authenticated conversational entry point for selected RideDesk records."""

import re

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from ..agents import support
from ..database import get_db
from ..models import Role, Ticket
from ..security.access import COOKIE, current_account, digest, permissions, session_account
from ..security.regions import check_ticket
from ..services import chat_intent
from ..services.operations import incident_chat
from ..tools.mcp_server import binding
from .auth import require_same_origin
from .operations import incidents
from .reviews.compliance import compliance_admin, local_compliance_admin
from .tickets import ticket_workbench

router = APIRouter()

# A complete command can request a preview only. Never send account IDs to the model.
ASSIGN_SUPPORT = re.compile(
    r"(?:please )?(?:assign|reassign) (?:all )?(?:(?:these|the|this) )?(?:matched )?tickets? to (op-[0-9]{2,4})(?:,? please)?"
)


class Conversation(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    record_id: str = Field(pattern=r"^(?:TKT-[a-zA-Z0-9_-]{1,48}|LC-[a-zA-Z0-9_-]{1,48}|[a-f0-9]{64})$")
    question: str = Field(min_length=1, max_length=1000, repr=False)
    previous_topic: str | None = Field(None, max_length=32)


def scope(db, request, account, ref):
    """Resolve scope from storage. Never trust a client-supplied specialist or a model grant."""
    try:
        if ref.startswith("LC-"):
            local_compliance_admin(request, compliance_admin(account))
            bound = binding(db, account, "driver_compliance", "licence_review", ref)
            return "compliance", {"licence"}, bound.evidence_version
        if not ref.startswith("TKT-"):
            snapshot = incidents.chat_snapshot(db.get_bind(), digest(request.cookies[COOKIE]), request.state.region, ref)
            choices = {"analysis"}
            if account.role == Role.ADMIN and "support" in permissions(account):
                choices.add("preview")
            return "incident", choices, snapshot
        check_ticket(db, ref)
        ticket = db.get(Ticket, ref)
        if ticket and ticket.access_label == "safety":
            bound = binding(db, account, "safety", "safety_review", ref)
            return "safety", chat_intent.TOPICS["safety"], bound.evidence_version
        bound = binding(db, account, "support", "ticket_overview", ref)
        choices = set(chat_intent.OVERVIEW)
        if ticket.assigned_to == account.id and ticket.category != "safety":
            choices.update(chat_intent.TOPICS.get(ticket.category, ()))
            if ticket.category == "fare_dispute":
                choices.add("gps_review")
            elif ticket.category == "payment":
                choices.add("payment_review")
        return "support", choices, bound.evidence_version
    except PermissionError:
        raise HTTPException(404, "Record unavailable") from None


@router.post("/ridedesk/chat", dependencies=[Depends(require_same_origin)])
async def converse(body: Conversation, request: Request, db: Session = Depends(get_db),
                   account=Depends(current_account)):
    ref, question = body.record_id, body.question
    engine, cookie = db.get_bind(), request.cookies[COOKIE]
    actor = account.id
    workspace, choices, version = await run_in_threadpool(scope, db, request, account, ref)
    phrase = chat_intent.normalize(question)
    if workspace == "incident" and (command := ASSIGN_SUPPORT.fullmatch(phrase)):
        if "preview" not in choices:
            raise HTTPException(403, "Access denied")
        return {"preview": True, "assignee": command[1].upper()}
    advice = workspace == "support" and chat_intent.REFUND_ADVICE.fullmatch(phrase)
    if not advice and (reason := chat_intent.denial(phrase)):
        if workspace == "support":
            ticket_workbench.deny_question(db, ref, actor, reason)
        raise HTTPException(422, "Restricted question")
    db.rollback()  # Release the read transaction while Support selects a task.

    async def recheck():
        current = session_account(db, digest(cookie))
        if current.id != actor or (workspace, choices, version) != await run_in_threadpool(
                scope, db, request, current, ref):
            raise HTTPException(409, "Selection changed. Refresh and try again.")
        db.rollback()

    async def ticket_answer(selected, previous):
        payload = ticket_workbench.ChatRequest(ticket_id=ref, question=question, previous_topic=previous)
        current = session_account(db, digest(cookie))
        return await ticket_workbench.support_conversation(request, payload, current, db, selected)

    async def incident_answer(selected, previous):
        payload = incident_chat.Question(question=question, previous_topic=previous)
        return await incidents.answer_incident(ref, payload, request, selected)

    return await support.converse(
        engine, cookie, ref, question, body.previous_topic, workspace=workspace, choices=choices,
        recheck=recheck, ticket_answer=ticket_answer, incident_answer=incident_answer,
    )
