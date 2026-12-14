"""Propose, approve, execute and reverse sensitive actions over the same-origin API."""

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session

from ...database import get_db
from ...models import Account, ActionProposal, Ticket
from ...security.access import COOKIE, current_account, digest, permissions, session_account
from ...services.actions import approvals, simulator
from ..auth import require_same_origin

router = APIRouter(prefix="/actions")

ACTION_ATTEMPTS = {
    "submit_proposal": "proposal_denied",
    "decide_proposal": "decision_denied",
    "execute_proposal": "execution_denied",
    "reverse_proposal": "reversal_denied",
}


def attempt_event(request: Request) -> str | None:
    return ACTION_ATTEMPTS.get(getattr(request.scope.get("route"), "name", ""))


def protect_action_write(request: Request, db: Session = Depends(get_db)):
    try:
        require_same_origin(request)
    except HTTPException:
        if event := attempt_event(request):
            with db.begin():
                approvals.audit(db, event, "origin_denied")
        raise


def audit_invalid_body(request: Request, event: str):
    """Record a malformed attempt without copying rejected request fields."""
    with Session(request.app.state.engine) as db, db.begin():
        db.connection().exec_driver_sql("BEGIN IMMEDIATE")
        actor = None
        try:
            require_same_origin(request)
            actor = session_account(db, digest(request.cookies.get(COOKIE, "")))
        except HTTPException:
            pass
        approvals.audit(db, event, "invalid_input", actor=actor)


@router.get("/draft/{ticket_id}")
def action_draft(ticket_id: str, action_type: approvals.ActionType,
                 actor: Account = Depends(current_account), db: Session = Depends(get_db)):
    return approvals.draft(db, actor, ticket_id, action_type)


@router.get("")
def action_queue(actor: Account = Depends(current_account), db: Session = Depends(get_db)):
    # Review grants reveal limited proposal summaries. They do not grant access to reports.
    grants = permissions(actor)
    allowed = []
    for action_type, label, request_grant in (
        ("refund", "support", "support"), ("deactivate_driver", "safety", "safety_team"),
    ):
        eligible = []
        if approvals.may_decide(actor, action_type):
            eligible.append(ActionProposal.requested_by != actor.id)
        if request_grant in grants:
            eligible.append(and_(ActionProposal.requested_by == actor.id, Ticket.assigned_to == actor.id))
        if eligible:
            allowed.append(and_(ActionProposal.action_type == action_type,
                                Ticket.access_label == label, or_(*eligible)))
    if not allowed:
        raise HTTPException(403, "action_access_required")
    actions = db.scalars(select(ActionProposal).join(Ticket, Ticket.id == ActionProposal.ticket_id)
                         .where(Ticket.deleted_at.is_(None), or_(*allowed)).order_by(ActionProposal.created_at.desc(), ActionProposal.id)
                         .limit(100))
    return {"items": [approvals.view(item) for item in actions]}


@router.post("", dependencies=[Depends(protect_action_write)])
def submit_proposal(body: approvals.Proposal, request: Request, db: Session = Depends(get_db)):
    with approvals.record_attempt(db, request.cookies.get(COOKIE, ""), "proposal") as actor:
        return approvals.submit(db, actor, body)


@router.post("/{action_id}/decision", dependencies=[Depends(protect_action_write)])
def decide_proposal(action_id: UUID, body: approvals.Decision, request: Request, db: Session = Depends(get_db)):
    with approvals.record_attempt(db, request.cookies.get(COOKIE, ""), "decision") as actor:
        return approvals.decide(db, actor, db.get(ActionProposal, str(action_id)), body)

@router.post("/{action_id}/execute", dependencies=[Depends(protect_action_write)])
def execute_proposal(action_id: UUID, body: simulator.EffectRequest, request: Request,
                     db: Session = Depends(get_db)):
    with approvals.record_attempt(db, request.cookies.get(COOKIE, ""), "execution") as actor:
        return simulator.apply(db, actor, str(action_id), body)


@router.post("/{action_id}/reverse", dependencies=[Depends(protect_action_write)])
def reverse_proposal(action_id: UUID, body: simulator.EffectRequest, request: Request,
                     db: Session = Depends(get_db)):
    with approvals.record_attempt(db, request.cookies.get(COOKIE, ""), "reversal") as actor:
        return simulator.apply(db, actor, str(action_id), body, reverse=True)
