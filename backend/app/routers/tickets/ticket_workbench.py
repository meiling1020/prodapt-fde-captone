"""Ticket views, Support analysis and chat, and Admin ticket deletion."""

from datetime import datetime, timezone
from time import monotonic
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ...agents import fraud
from ...agents.support import FareFollowUp, answer_route_question, answer_ticket_overview, investigate, next_step_answer
from ...database import get_db
from ...models import (
    Account, ActionProposal, AuditEvent, ReportOriginal, Role, SafetyQueueItem, SourceEvent, Ticket,
    TicketAssignmentAudit,
)
from ...security.access import COOKIE, assigned_case, current_account, digest, permissions, session_account
from ...security.regions import check_ticket, ticket_scope
from ...security.scopes import TASKS
from ...tools.mcp_server import TOOLS, binding
from ...services import chat_intent
from ...services.audit import record_access_denial, store_traces, trace_event
from ...services.evidence import policy_pdfs
from ...services.evidence.geography import coarse_zone, trip_city
from ...services.tickets.intake import report_fields
from ...services.tickets.policy import find_ticket_policy, resolve_ticket_policy, ticket_policy_scope, verified_report_trip
from ..auth import require_same_origin
from .safety import visible_safety_items

router = APIRouter()

FARE_FOLLOW_UPS: dict[str, FareFollowUp] = {
    "why was the fare higher": "higher_fare",
    "why was my fare higher": "higher_fare",
    "why was i charged more": "higher_fare",
    "why did i get charged more": "higher_fare",
    "why was the fare higher than estimated": "higher_fare",
    "why did the fare go up": "higher_fare",
    "why did they pay more": "higher_fare",
    "why was the rider charged more": "higher_fare",
    "how much can be refunded": "refund",
    "how much can i refund": "refund",
    "how much can we refund": "refund",
    "how much should i refund": "refund",
    "how much should we refund": "refund",
    "what can i refund": "refund",
    "how much is the refund": "refund",
    "what refund is recommended": "refund",
    "what is the refund amount": "refund",
    "what's the recommended refund": "refund",
    "which fare policy applies": "policy",
    "what fare policy applies": "policy",
    "what policy applies": "policy",
    "which policy applies here": "policy",
    "what rule applies here": "policy",
    "how was the refund calculated": "refund_reason",
    "why that refund amount": "refund_reason",
}
WHY_FOLLOW_UPS = {"why", "why is that", "why's that", "why that amount", "how so", "can you explain why"}
ROUTE_QUESTIONS = {
    "analyse route", "analyze route", "did the trip take a detour", "how long was the measured route",
    "what does the route evidence show", "was there a route deviation",
}
ASSIGNMENT_GRANTS = {"support": "support", "safety": "safety_team"}


class AnalysisRequest(BaseModel):
    # The caller selects a task, never a fare, policy, trip or refund amount.
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    task: Literal["fare_dispute", "route_complaint"] | None = None
    version: Literal["v1"] = "v1"
    question: str | None = Field(default=None, min_length=1, max_length=1000, repr=False)


class ChatRequest(AnalysisRequest):
    ticket_id: str = Field(pattern=r"^TKT-[a-zA-Z0-9_-]{1,48}$")
    question: str = Field(min_length=1, max_length=1000, repr=False)
    previous_topic: FareFollowUp | None = None


class AssignmentRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    assigned_to: str = Field(min_length=1, max_length=64)
    expected_assigned_to: str | None = Field(min_length=1, max_length=64)


async def support_result(request: Request, db: Session, case: Ticket, question: str | None,
                         *, actor_id: str, chat: bool = False, topic: FareFollowUp | None = None) -> dict:
    """Execute only server-selected tasks. The analysis endpoint retains its explicit commands."""
    route_only = case.category == "route"
    follow_up = None if route_only else topic
    next_step = topic == "next_step"
    commands = {"analyse route", "analyze route"} if route_only else {"analyse dispute", "analyze dispute"}
    if not chat and question and chat_intent.normalize(question) not in commands:
        location = any(word in question.casefold() for word in (
            "home", "address", "location", "history", "lives", "residence", "coordinates",
        ))
        deny_question(db, case.id, actor_id, "restricted_location" if location else "unsupported_question")

    # MCP binds the case to the stored trip and rider. No question text leaves this handler.
    ticket_id = case.id
    engine = db.get_bind()
    token = request.cookies[COOKIE]
    # Release the request's read connection before MCP opens its own sessions.
    db.rollback()
    started = monotonic()
    result = await investigate(engine, token, ticket_id, follow_up=follow_up,
                               use_model=not chat, route_only=route_only)
    expected_version = result.pop("_evidence_version", None)
    if expected_version:
        # Recheck the session and scoped evidence before returning the recommendation.
        try:
            with Session(engine) as fresh:
                actor = session_account(fresh, digest(token))
                task = "route_complaint" if route_only else "fare_dispute"
                current = binding(fresh, actor, "support", task, ticket_id)
                if current.evidence_version != expected_version:
                    raise HTTPException(409, "Evidence changed. Retry the analysis.")
        except PermissionError:
            raise HTTPException(404, "Record unavailable") from None
    await run_in_threadpool(store_traces, engine, [trace_event(
        "support_chat" if chat else "route_analysis" if route_only else "dispute_analysis",
        result["recommendation"], ticket_id=ticket_id,
        duration_ms=round((monotonic() - started) * 1000))])
    if chat and route_only:
        reply = answer_route_question(result)
        if next_step:
            reply["chat_answer"] = next_step_answer(result)
        reply["chat_topic"] = topic or "route"
        return reply
    if follow_up:
        result["chat_topic"] = follow_up
        if follow_up == "next_step":
            result["chat_answer"] = next_step_answer(result)
        result.setdefault("chat_answer", "I can't answer from the current evidence. " + result["explanation"])
    return result


@router.get("/tickets")
def assigned_cases(account: Account = Depends(current_account), db: Session = Depends(get_db)):
    if "support" not in permissions(account):
        raise HTTPException(403, "Access denied")
    # Scope before selecting metadata. Free text and trip identifiers stay restricted.
    rows = db.execute(
        select(Ticket, ReportOriginal.reported_at, ReportOriginal.trip_id.is_not(None))
        .outerjoin(ReportOriginal, ReportOriginal.ticket_id == Ticket.id)
        .where(ticket_scope(db), Ticket.assigned_to == account.id, Ticket.access_label == "support", Ticket.deleted_at.is_(None))
        .order_by(Ticket.created_at.desc(), Ticket.id)
    )
    return {"items": [{**ticket_metadata(ticket), "reported_at": date, "has_trip": linked}
                      for ticket, date, linked in rows]}


def require_support_agent(actor: Account):
    if actor.role != Role.SUPPORT or "support" not in permissions(actor):
        raise HTTPException(403, "Access denied")


def unassigned_support(db: Session):
    return select(Ticket).where(
        ticket_scope(db), Ticket.access_label == "support", Ticket.assigned_to.is_(None),
        Ticket.deleted_at.is_(None), Ticket.status != "resolved",
    )


@router.get("/tickets/unassigned")
def available_cases(actor: Account = Depends(current_account), db: Session = Depends(get_db)):
    try:
        require_support_agent(actor)
    except HTTPException:
        record_access_denial(db, "ticket_assignment", "assignment_scope_required", actor.id)
        raise
    tickets = db.scalars(unassigned_support(db).order_by(Ticket.created_at.desc(), Ticket.id))
    return {"items": [ticket_metadata(ticket) for ticket in tickets]}


@router.get("/tickets/admin-workbench")
def admin_workbench(account: Account = Depends(current_account), db: Session = Depends(get_db)):
    grants = permissions(account)
    if account.role != Role.ADMIN or not grants.intersection({"support", "safety_team"}):
        raise HTTPException(403, "Access denied")
    items = []
    if "safety_team" in grants:
        items.extend({**item, "kind": "safety", "assignment": "Me" if item["assigned_to_me"] else "Unassigned"}
                     for item in visible_safety_items(account, db))
    if "support" in grants:
        # Admin oversight lists ordinary ticket metadata. Report contents and actions still require assignment.
        tickets = db.scalars(select(Ticket).where(ticket_scope(db), Ticket.access_label == "support", Ticket.deleted_at.is_(None))
                             .order_by(Ticket.created_at.desc(), Ticket.id))
        items.extend({**ticket_metadata(ticket), "kind": "support", "category": ticket.category,
                      "severity": None, "queue_received_at": ticket.created_at,
                      "assigned_to_me": ticket.assigned_to == account.id,
                      "assignment": "Me" if ticket.assigned_to == account.id else ticket.assigned_to or "Unassigned"}
                     for ticket in tickets)
    return {"items": items}


def assignment_ticket(db: Session, actor: Account, ticket_id: str) -> tuple[Ticket, str]:
    grants = permissions(actor)
    if actor.role != Role.ADMIN or not grants.intersection(ASSIGNMENT_GRANTS.values()):
        raise HTTPException(403, "Access denied")
    ticket = db.get(Ticket, ticket_id)
    if not ticket or ticket.deleted_at or ASSIGNMENT_GRANTS.get(ticket.access_label) not in grants:
        raise HTTPException(404, "Record unavailable")
    grant = ASSIGNMENT_GRANTS[ticket.access_label]
    if ticket.access_label == "safety":
        owner = db.get(Account, ticket.assigned_to) if ticket.assigned_to else None
        if (not db.get(SafetyQueueItem, ticket_id)
                or (owner and grant in permissions(owner) and owner.id != actor.id)):
            raise HTTPException(404, "Record unavailable")
    return ticket, grant


@router.get("/tickets/{ticket_id}/assignment")
def assignment_options(ticket_id: str, actor: Account = Depends(current_account), db: Session = Depends(get_db)):
    try:
        ticket, grant = assignment_ticket(db, actor, ticket_id)
    except HTTPException:
        record_access_denial(db, "ticket_assignment", "assignment_scope_required", actor.id)
        raise
    reviewers = db.scalars(select(Account).where(Account.active.is_(True)).order_by(Account.id))
    return {"assigned_to": ticket.assigned_to, "reviewers": [reviewer.id for reviewer in reviewers
                                                            if grant in permissions(reviewer)]}


@router.post("/tickets/{ticket_id}/assignment", dependencies=[Depends(require_same_origin)])
def change_assignment(ticket_id: str, body: AssignmentRequest, request: Request, db: Session = Depends(get_db)):
    return assign_ticket(ticket_id, request, db, body)


@router.post("/tickets/{ticket_id}/claim", dependencies=[Depends(require_same_origin)])
def claim_support_ticket(ticket_id: str, request: Request, db: Session = Depends(get_db)):
    return assign_ticket(ticket_id, request, db, None)


def assign_ticket(ticket_id: str, request: Request, db: Session, change: AssignmentRequest | None):
    actor_id = None
    try:
        with db.begin():
            # Serialize the ownership check with claims, Admin transfers and deletions.
            db.connection().exec_driver_sql("BEGIN IMMEDIATE")
            actor = session_account(db, digest(request.cookies.get(COOKIE, "")))
            actor_id = actor.id
            if change is None:
                require_support_agent(actor)
                ticket = db.scalar(unassigned_support(db).where(Ticket.id == ticket_id))
                if ticket is None:
                    raise HTTPException(404, "Record unavailable")
                reviewer = actor
            else:
                ticket, grant = assignment_ticket(db, actor, ticket_id)
                reviewer = db.get(Account, change.assigned_to)
                if not reviewer or grant not in permissions(reviewer):
                    raise HTTPException(422, "Reviewer unavailable for this queue")
                if ticket.assigned_to == reviewer.id:
                    return {"ticket_id": ticket.id, "assigned_to": reviewer.id, "assigned_to_me": reviewer.id == actor.id}
                if ticket.assigned_to != change.expected_assigned_to:
                    raise HTTPException(409, "Assignment changed. Reload the ticket.")
            pending = db.scalar(select(ActionProposal.id).where(
                ActionProposal.ticket_id == ticket.id,
                ActionProposal.status.in_(("proposed", "approved")),
            ).limit(1))
            if pending:
                raise HTTPException(409, "Complete the pending approval or simulation before changing assignment.")
            db.add(TicketAssignmentAudit(ticket_id=ticket.id, actor_id=actor.id, previous_assignee=ticket.assigned_to,
                                         assignee=reviewer.id, occurred_at=datetime.now(timezone.utc).isoformat()))
            ticket.assigned_to = reviewer.id
            return {"ticket_id": ticket.id, "assigned_to": reviewer.id, "assigned_to_me": reviewer.id == actor.id}
    except HTTPException as error:
        if error.status_code in (401, 403, 404):
            record_access_denial(db, "ticket_assignment", "assignment_scope_required", actor_id)
        raise


@router.post("/tickets/{ticket_id}/delete", dependencies=[Depends(require_same_origin)])
def delete_ticket(ticket_id: str, request: Request, db: Session = Depends(get_db)):
    with db.begin():
        # Serialize deletion with Safety acknowledgement and action writes.
        db.connection().exec_driver_sql("BEGIN IMMEDIATE")
        actor = current_account(request, db)
        if actor.role != Role.ADMIN:
            raise HTTPException(403, "Access denied")
        ticket = db.get(Ticket, ticket_id)
        grants = permissions(actor)
        if not ticket or ticket.access_label not in ("support", "safety"):
            raise HTTPException(404, "Record unavailable")
        if ticket.access_label == "safety":
            if "safety_team" not in grants or ticket.assigned_to != actor.id:
                raise HTTPException(404, "Record unavailable")
            queue = db.get(SafetyQueueItem, ticket_id)
            if not queue or not queue.human_acknowledged_at:
                raise HTTPException(409, "Acknowledge the Safety report before deleting it")
        elif "support" not in grants:
            raise HTTPException(404, "Record unavailable")
        if not ticket.deleted_at:
            active_action = db.scalar(select(ActionProposal.id).where(
                ActionProposal.ticket_id == ticket_id,
                ActionProposal.status.in_(("proposed", "approved", "verified")),
            ).limit(1))
            if active_action:
                raise HTTPException(409, "The ticket has a pending approval or an active action")
            ticket.deleted_at = datetime.now(timezone.utc).isoformat()
            db.add(AuditEvent(ticket_id=ticket_id, actor_id=actor.id,
                              event="ticket_deleted", occurred_at=ticket.deleted_at))
    return {"ticket_id": ticket_id, "deleted": True}


# The summary is a session-protected read. Only POSTs need the origin guard.
@router.get("/tickets/{ticket_id}")
def case_summary(ticket_id: str, account: Account = Depends(current_account),
                 db: Session = Depends(get_db)):
    """Return safe workflow metadata after the access check."""
    return ticket_metadata(assigned_case(db, account, ticket_id))


@router.get("/tickets/{ticket_id}/policy")
def ticket_policy(ticket_id: str, request: Request, account: Account = Depends(current_account),
                  db: Session = Depends(get_db)):
    scope = ticket_policy_scope(db, account, ticket_id)
    try:
        bind = db.get_bind()
        result, doc = find_ticket_policy(bind, scope)
        if doc is None:
            return result
        with Session(bind) as fresh:
            actor = session_account(fresh, digest(request.cookies[COOKIE]))
            if ticket_policy_scope(fresh, actor, ticket_id) != scope:
                return {"status": "needs_review", "citations": []}
        if resolve_ticket_policy(scope) != doc:
            return {"status": "needs_review", "citations": []}
        return result
    except policy_pdfs.CatalogueError:
        raise HTTPException(503, "Policy catalogue unavailable") from None


@router.get("/tickets/{ticket_id}/report")
def assigned_report(ticket_id: str, account: Account = Depends(current_account), db: Session = Depends(get_db)):
    # The assigned reviewer can read the narrative in the detail view, away from model tools.
    ticket = assigned_case(db, account, ticket_id)
    report = db.get(ReportOriginal, ticket.id)
    if report is None:
        raise HTTPException(404, "Report unavailable")
    trip = verified_report_trip(db, ticket, report)
    summary = None
    if trip:
        payload = trip.payload
        city = trip_city(db, payload["provenance"])
        summary = {key: coarse_zone(db, city, payload[key]) for key in ("pickup_zone", "dropoff_zone")}
        summary.update({key: payload[key] for key in ("pickup_time", "dropoff_time")})
    return {"description": report.description, "trip_id": report.trip_id,
            "trip": summary, **report_fields(report)}


@router.get("/tickets/{ticket_id}/payments")
def ticket_payments(ticket_id: str, account: Account = Depends(current_account), db: Session = Depends(get_db)):
    ticket = assigned_case(db, account, ticket_id)
    if ticket.category != "payment":
        raise HTTPException(404, "Record unavailable")
    report = db.get(ReportOriginal, ticket.id)
    trip = verified_report_trip(db, ticket, report)
    if not trip:
        return {"status": "trip_unavailable", "events": [], "has_more": False}

    # Project only published payment activity for the currently verified trip.
    limit = 20
    rows = db.scalars(select(SourceEvent.payload).where(
        SourceEvent.source == "payments", SourceEvent.trip_id == trip.reference,
        SourceEvent.processed_at.is_not(None),
    ).order_by(SourceEvent.event_time.desc(), SourceEvent.reference).limit(limit + 1)).all()
    events = [{key: row[key] for key in ("status", "amount", "currency", "occurred_at")} for row in rows[:limit]]
    return {"status": "available", "events": events, "has_more": len(rows) > limit}


def ticket_metadata(ticket):
    return {"ticket_id": ticket.id, "type": ticket.category, "title": ticket.title,
            "status": ticket.status, "created_at": ticket.created_at}


@router.post("/tickets/{ticket_id}/analysis", dependencies=[Depends(require_same_origin)])
async def analyse_case(request: Request, ticket_id: str,
                       body: AnalysisRequest = AnalysisRequest(),
                       account: Account = Depends(current_account), db: Session = Depends(get_db)):
    """Recheck permissions and assignment on each request, including retries."""
    case = assigned_case(db, account, ticket_id)
    if case.category not in ("fare_dispute", "route"):
        raise HTTPException(422, "Analysis task does not match the ticket category")
    if body.task and (body.task == "route_complaint") != (case.category == "route"):
        raise HTTPException(422, "Analysis task does not match the ticket category")
    return await support_result(request, db, case, body.question, actor_id=account.id)


def deny_question(db, ticket_id, actor_id, reason):
    reason = reason or "unsupported_question"
    db.add(AuditEvent(ticket_id=ticket_id, actor_id=actor_id, event=f"access_denied:{reason}",
                      occurred_at=datetime.now(timezone.utc).isoformat()))
    db.commit()
    if reason == "restricted_location":
        raise HTTPException(403, "I can’t disclose or infer a rider’s home address or location history.")
    raise HTTPException(403, "This question is unavailable for the selected ticket.")


# Suggestions are questions, never tool calls or client-controlled arguments.
TOOL_QUESTIONS = {
    "ticket_summary": "What is this ticket about?",
    "trip_summary": "How long was the trip?",
    "route_summary": "What does the route evidence show?",
    "fare_breakdown": "Why was the fare higher?",
    "payment_status": "What is the payment status?",
    "policy_search": "Which fare policy applies?",
    "classify_safety_report": "Why was this severity assigned?",
    "get_safety_policy": "What should I do next?",
    "get_safety_case_status": "Has this been acknowledged?",
}


@router.get("/tickets/{ticket_id}/chat-tools")
def chat_tools(ticket_id: str, account: Account = Depends(current_account), db: Session = Depends(get_db)):
    case = db.get(Ticket, ticket_id)
    if not case or case.deleted_at:
        raise HTTPException(404, "Record unavailable")
    tasks = ["safety_review"] if case.access_label == "safety" else ["ticket_overview"]
    if case.access_label == "support" and case.assigned_to == account.id:
        if case.category in {"fare_dispute", "route"}:
            tasks.append("fare_dispute" if case.category == "fare_dispute" else "route_complaint")
    names = set()
    for task in tasks:
        agent, _, tools = TASKS[task]
        try:
            binding(db, account, agent, task, ticket_id)
        except PermissionError:
            continue
        names.update(tools)
    if not names:
        raise HTTPException(404, "Record unavailable")
    return {"tools": [{"name": name, "description": TOOLS[name], "question": question}
                      for name, question in TOOL_QUESTIONS.items() if name in names]}


@router.post("/chat", dependencies=[Depends(require_same_origin)])
async def case_question(request: Request, body: ChatRequest, account: Account = Depends(current_account),
                        db: Session = Depends(get_db)):
    return await support_conversation(request, body, account, db)


async def support_conversation(request, body, account, db, selected=None):
    check_ticket(db, body.ticket_id)
    phrase = chat_intent.normalize(body.question)
    if "support" not in permissions(account):
        raise HTTPException(403, "Access denied")
    try:
        binding(db, account, "support", "ticket_overview", body.ticket_id)
    except PermissionError:
        raise HTTPException(404, "Record unavailable") from None
    advice = bool(chat_intent.REFUND_ADVICE.fullmatch(phrase))
    if advice:
        # Canonical read-only intent. Chat never calls the approval service.
        phrase = "what refund is recommended"
    if reason := chat_intent.denial(phrase):
        deny_question(db, body.ticket_id, account.id, reason)
    overview = selected or chat_intent.overview_topic(phrase)
    if overview in chat_intent.OVERVIEW:
        return await answer_ticket_overview(db.get_bind(), request.cookies[COOKIE], body.ticket_id, overview)
    visible = db.get(Ticket, body.ticket_id)
    if visible.assigned_to != account.id and not (chat_intent.cues(phrase) - chat_intent.OVERVIEW):
        return {"ticket_id": body.ticket_id, "evidence": [], "clarify": True,
                "chat_answer": "Would you like the ticket summary, status or assignee?"}
    case = assigned_case(db, account, body.ticket_id)
    domain = case.category
    if advice and domain != "fare_dispute":
        return {"ticket_id": body.ticket_id, "evidence": [], "chat_answer":
                "I need a verified fare dispute to assess a refund. Review the payment evidence first."}
    actor_id = account.id
    token = request.cookies[COOKIE]
    # Keep explicit workbench commands deterministic, including for offline demos.
    commands = {"analyse dispute", "analyze dispute"} if domain == "fare_dispute" else set()
    if domain == "route":
        commands = ROUTE_QUESTIONS
    topic = selected or (FARE_FOLLOW_UPS.get(phrase) if domain == "fare_dispute" else None)
    if not topic and phrase not in commands:
        engine = db.get_bind()
        db.rollback()
        topic = await chat_intent.resolve(phrase, domain, body.previous_topic, engine, body.ticket_id)
        account = session_account(db, digest(token))
        case = assigned_case(db, account, body.ticket_id)
        if case.category != domain or account.id != actor_id:
            raise HTTPException(409, "Ticket changed. Refresh the queue.")
        if not topic:
            prompt = chat_intent.QUESTIONS.get(domain, "Do you need the ticket summary, status or assignment?")
            if phrase in WHY_FOLLOW_UPS and not body.previous_topic and domain == "fare_dispute":
                prompt = "What would you like me to explain about the fare, refund, or policy?"
            return {"ticket_id": body.ticket_id, "evidence": [], "chat_answer": prompt, "clarify": True}
    if domain == "payment" and topic in {"payment", "payment_review"}:
        activity = ticket_payments(body.ticket_id, account, db)
        if topic == "payment_review":
            statuses = tuple(event["status"] for event in activity["events"])
            answer = fraud.review_payment(body.ticket_id, verified=activity["status"] == "available",
                                          statuses=statuses, partial=activity["has_more"])
            return {"ticket_id": body.ticket_id, "chat_answer": answer, "chat_topic": topic,
                    "evidence": [body.ticket_id] if statuses else []}
        if activity["status"] == "trip_unavailable":
            answer = "I need a verified trip to check the payment status."
        elif not activity["events"]:
            answer = "No payment activity is available for the verified trip."
        else:
            state = activity["events"][0]["status"]
            answer = f"The latest recorded payment event is {state}. This is separate from the ticket status."
        return {"ticket_id": body.ticket_id, "chat_answer": answer, "chat_topic": topic, "evidence": [body.ticket_id]}
    if domain in {"lost_item", "payment"} and topic in {"policy", "next_step"}:
        result = await run_in_threadpool(ticket_policy, body.ticket_id, request, account, db)
        if result["status"] != "matches" or not result["citations"]:
            return {"ticket_id": body.ticket_id, "evidence": [],
                    "chat_answer": "I couldn't verify an applicable policy. Request a manual review."}
        clause = result["citations"][0]
        return {"ticket_id": body.ticket_id, "chat_answer": clause["passage"], "chat_topic": topic,
                "evidence": [clause["clause_id"]]}
    result = await support_result(request, db, case, body.question, actor_id=account.id, chat=True, topic=topic)
    if advice:
        if result["recommendation"] == "refund":
            result["chat_answer"] += (
                " Check the calculation against the proposal. Only an authorized reviewer other than "
                "the requester can approve it in Approvals. Chat has taken no action.")
        elif result["recommendation"] == "needs_review":
            result["chat_answer"] = "Hold off on approval and request manual review. " + result["explanation"]
    return result
