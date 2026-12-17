"""Save and display a simulated outcome reply without sending an external message."""

from datetime import datetime, timezone
from time import monotonic

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ...database import get_db
from ...models import Account, ActionProposal, AuditEvent, Refund, ReportOriginal, RiderAlias, SafetyQueueItem, Ticket, TicketReply
from ...security.access import COOKIE, current_account, digest, permissions, session_account
from ...services import generation
from ...services.audit import model_traces, record_access_denial, store_traces
from ...services.evidence import policy_pdfs
from ...services.tickets.policy import find_ticket_policy, meets_policy_threshold, resolve_ticket_policy, ticket_policy_scope
from ...services.tickets.reply_drafts import REVIEWED_POLICY_HASHES, RIDER_GUIDANCE, ReplyFacts, TOPICS, reported_issue
from ..auth import require_same_origin

router = APIRouter()
REPLY_GRANTS = {"support": "support", "safety": "safety_team"}


class ReplyRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    message: str = Field(min_length=1, max_length=2000, repr=False)


def authorised_ticket(db: Session, actor: Account, ticket_id: str) -> Ticket:
    grants = permissions(actor)
    if not grants.intersection(REPLY_GRANTS.values()):
        raise HTTPException(403, "Access denied")
    ticket = db.get(Ticket, ticket_id)
    if (not ticket or ticket.deleted_at or ticket.assigned_to != actor.id
            or REPLY_GRANTS.get(ticket.access_label) not in grants):
        raise HTTPException(404, "Record unavailable")
    return ticket


def reply_fields(reply: TicketReply) -> dict[str, str]:
    return {"ticket_id": reply.ticket_id, "message": reply.message, "sent_at": reply.sent_at}


def draft_context(engine, token_hash: str, ticket_id: str):
    with Session(engine) as db:
        actor_id = None
        try:
            actor = session_account(db, token_hash)
            actor_id = actor.id
            ticket = authorised_ticket(db, actor, ticket_id)
        except HTTPException:
            record_access_denial(db, "ticket_reply", "assignment_scope_required", actor_id)
            raise
        report = db.get(ReportOriginal, ticket_id)
        if report is None:
            raise HTTPException(409, "This ticket has no rider report to reply to.")
        if db.get(TicketReply, ticket_id):
            raise HTTPException(409, "An outcome reply has already been sent. Refresh the ticket to view it.")
        category = ticket.category if ticket.category in TOPICS else "general"
        refund = category in ("fare_dispute", "payment") and db.scalar(
            select(Refund.id).join(ActionProposal).where(
                ActionProposal.ticket_id == ticket_id, ActionProposal.status == "verified",
                Refund.reversed_at.is_(None),
            ).limit(1)
        ) is not None
        scope = ticket_policy_scope(db, actor, ticket_id)
        queue = db.get(SafetyQueueItem, ticket_id) if ticket.access_label == "safety" else None
        return ReplyFacts(
            category=category, refund_verified=refund, ticket_status=ticket.status,
            trip_linked=bool(report.trip_id), needs_trip_follow_up=report.needs_trip_follow_up,
            severity=queue.severity if queue else None,
            reported_issue=None if queue else reported_issue(category, report.description),
        ), scope


def verified_guidance(scope, document, citation):
    """Retrieval proposes a reference. Only the applicable, pinned PDF can confirm it."""
    if (not document or not isinstance(citation, dict) or document != resolve_ticket_policy(scope)
            or REVIEWED_POLICY_HASHES.get(document.policy_id) != document.sha256
            or citation.get("policy_id") != document.policy_id or citation.get("version") != document.version
            or citation.get("file") != document.file):
        return False
    clauses = policy_pdfs.extract_clauses(policy_pdfs.CORPUS, document)
    return any(row["clause_id"] in RIDER_GUIDANCE and all(citation.get(k) == v for k, v in row.items())
               for row in clauses.values())


@router.post("/tickets/{ticket_id}/reply/draft", dependencies=[Depends(require_same_origin)])
async def generate_reply(ticket_id: str, request: Request):
    engine = request.app.state.engine
    token = digest(request.cookies.get(COOKIE, ""))
    facts, scope = await run_in_threadpool(draft_context, engine, token, ticket_id)
    try:
        result, document = await run_in_threadpool(find_ticket_policy, engine, scope)
        if (facts, scope) != await run_in_threadpool(draft_context, engine, token, ticket_id):
            raise HTTPException(409, "The ticket or applicable policy changed. Generate a new draft.")
        citation = next(iter(result.get("citations") or []), None)
        if (result.get("status") != "matches"
                or not await run_in_threadpool(verified_guidance, scope, document, citation)):
            raise HTTPException(409, "No verified policy guidance is available. Write the reply manually.")
        use_policy = meets_policy_threshold(citation)
        grounded = facts.model_copy(update={
            "policy_clause_id": citation["clause_id"] if use_policy else None,
            "policy_excluded": not use_policy,
        })
        draft = await generation.generator.reply(grounded, monotonic() + 8)
        if (facts, scope) != await run_in_threadpool(draft_context, engine, token, ticket_id):
            raise HTTPException(409, "The ticket or applicable policy changed. Generate a new draft.")
        if document != await run_in_threadpool(resolve_ticket_policy, scope):
            raise HTTPException(409, "The applicable policy changed. Generate a new draft.")
        await run_in_threadpool(policy_pdfs.extract_clauses, policy_pdfs.CORPUS, document)
    except policy_pdfs.CatalogueError:
        raise HTTPException(503, "Policy search is unavailable. Try again or write the reply manually.") from None
    await run_in_threadpool(store_traces, engine, model_traces(ticket_id, draft))
    if not draft.note:
        raise HTTPException(503, "A model draft is unavailable. Try again or write your reply.")
    return {
        "message": draft.note,
        "generation_mode": draft.mode,
        "policy_citation": {key: citation[key] for key in ("clause_id", "file", "page")} if use_policy else None,
    }


@router.get("/tickets/{ticket_id}/reply")
def ticket_reply(ticket_id: str, actor: Account = Depends(current_account), db: Session = Depends(get_db)):
    try:
        ticket = authorised_ticket(db, actor, ticket_id)
    except HTTPException:
        record_access_denial(db, "ticket_reply", "assignment_scope_required", actor.id)
        raise
    has_report = db.scalar(select(ReportOriginal.ticket_id).where(ReportOriginal.ticket_id == ticket.id)) is not None
    reply = db.get(TicketReply, ticket.id)
    return {"available": has_report, "reply": reply_fields(reply) if reply else None}


@router.post("/tickets/{ticket_id}/reply", dependencies=[Depends(require_same_origin)])
def send_reply(ticket_id: str, body: ReplyRequest, request: Request, db: Session = Depends(get_db)):
    actor_id = None
    try:
        with db.begin():
            # Serialize against reassignment, deletion and other attempts to send the outcome.
            db.connection().exec_driver_sql("BEGIN IMMEDIATE")
            actor = session_account(db, digest(request.cookies.get(COOKIE, "")))
            actor_id = actor.id
            ticket = authorised_ticket(db, actor, ticket_id)
            if db.scalar(select(ReportOriginal.ticket_id).where(ReportOriginal.ticket_id == ticket.id)) is None:
                raise HTTPException(409, "This ticket has no rider report to reply to.")
            reply = db.get(TicketReply, ticket.id)
            if reply:
                if reply.message != body.message:
                    raise HTTPException(409, "An outcome reply has already been sent. Refresh the ticket to view it.")
            else:
                at = datetime.now(timezone.utc).isoformat()
                reply = TicketReply(ticket_id=ticket.id, message=body.message, sent_at=at)
                db.add(reply)
                db.add(AuditEvent(ticket_id=ticket.id, actor_id=actor.id,
                                  event="ticket_reply_simulated", occurred_at=at))
            result = reply_fields(reply)
    except HTTPException as err:
        if err.status_code in (401, 403, 404):
            record_access_denial(db, "ticket_reply", "assignment_scope_required", actor_id)
        raise
    return result


@router.get("/reports/replies")
def rider_replies(actor: Account = Depends(current_account), db: Session = Depends(get_db)):
    if "report_issue" not in permissions(actor):
        record_access_denial(db, "ticket_reply", "rider_account_required", actor.id)
        raise HTTPException(403, "Access denied")
    replies = db.scalars(
        select(TicketReply).join(ReportOriginal)
        .join(RiderAlias, RiderAlias.alias == ReportOriginal.rider_alias)
        .where(RiderAlias.reference == actor.id)
        .order_by(TicketReply.sent_at.desc(), TicketReply.ticket_id)
    )
    return {"items": [reply_fields(reply) for reply in replies]}
