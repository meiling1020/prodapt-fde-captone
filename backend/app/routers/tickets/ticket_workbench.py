"""Ticket views, Support analysis and chat, and Admin ticket deletion."""

from datetime import datetime, timezone
from time import monotonic
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ...agents.support import FareFollowUp, answer_ticket_overview, investigate
from ...database import get_db
from ...models import (
    Account, ActionProposal, AuditEvent, ReportOriginal, RiderAlias, Role, SafetyQueueItem, SourceEvent, Ticket,
)
from ...security.access import COOKIE, assigned_case, current_account, digest, permissions, session_account
from ...tools.mcp_server import binding
from ...services.audit import store_traces, trace_event
from ...services.evidence.geography import coarse_zone, trip_city
from ...services.tickets.intake import REPORT_TRIP_SOURCES, report_fields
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
OVERVIEW_QUESTIONS = {
    "what is this ticket about": "summary", "summarize this ticket": "summary", "summarise this ticket": "summary",
    "what is the status": "status", "what is the status of this ticket": "status",
    "who is assigned": "assignment", "who is assigned to this ticket": "assignment",
}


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


async def support_result(request: Request, db: Session, case: Ticket, question: str | None,
                         *, actor_id: str, chat: bool = False, previous_topic: FareFollowUp | None = None) -> dict:
    """Accept only complete supported phrases for this case."""
    phrase = " ".join(question.casefold().split()).rstrip("?!.").rstrip() if question else ""
    route_only = case.category == "route" and not chat
    follow_up = None
    if chat:
        phrase = phrase.replace("’", "'").removeprefix("and ").removeprefix("please ")
        phrase = phrase.removesuffix(" please").rstrip(", ").removesuffix(" for this ticket").removesuffix(" for this trip")
        follow_up = FARE_FOLLOW_UPS.get(phrase)
        if phrase in WHY_FOLLOW_UPS:
            if previous_topic is None:
                return {"ticket_id": case.id, "evidence": [],
                        "chat_answer": "What would you like me to explain about the fare, refund, or policy?"}
            # The prior topic only selects an explanation. It supplies no evidence or permissions.
            follow_up = "refund_reason" if previous_topic == "refund" else previous_topic
    # Match the complete question so adding a private request still fails closed.
    commands = {"analyse route", "analyze route"} if route_only else {"analyse dispute", "analyze dispute"}
    if question and phrase not in commands and follow_up is None:
        # Deny by default. Even an indirect request cannot trigger location reconstruction.
        location = any(word in question.casefold() for word in (
            "home", "address", "location", "history", "lives", "residence", "coordinates",
        ))
        reason = "restricted_location" if location else "unsupported_question"
        # Record the authenticated operator and fixed reason. The question stays out of the audit.
        db.add(AuditEvent(ticket_id=case.id, actor_id=actor_id, event=f"access_denied:{reason}",
                          occurred_at=datetime.now(timezone.utc).isoformat()))
        db.commit()
        detail = ("I can’t disclose or infer a rider’s home address or location history."
                  if location else "Only route complaint analysis is available." if route_only
                  else "Only fare dispute analysis is available.")
        raise HTTPException(403, detail)

    # MCP binds the case to the stored trip and rider. No question text leaves this handler.
    started = monotonic()
    result = await investigate(db.get_bind(), request.cookies[COOKIE], case.id, follow_up=follow_up,
                               use_model=not chat, route_only=route_only)
    expected_version = result.pop("_evidence_version", None)
    if expected_version:
        # Recheck the session and scoped evidence before returning the recommendation.
        try:
            with Session(db.get_bind()) as fresh:
                actor = session_account(fresh, digest(request.cookies[COOKIE]))
                task = "route_complaint" if route_only else "fare_dispute"
                current = binding(fresh, actor, "support", task, case.id)
                if current.evidence_version != expected_version:
                    raise HTTPException(409, "Evidence changed. Retry the analysis.")
        except PermissionError:
            raise HTTPException(404, "Record unavailable") from None
    await run_in_threadpool(store_traces, db.get_bind(), [trace_event(
        "support_chat" if chat else "route_analysis" if route_only else "dispute_analysis",
        result["recommendation"], ticket_id=case.id,
        duration_ms=round((monotonic() - started) * 1000))])
    if follow_up:
        result["chat_topic"] = follow_up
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
        .where(Ticket.assigned_to == account.id, Ticket.access_label == "support", Ticket.deleted_at.is_(None))
        .order_by(Ticket.created_at.desc(), Ticket.id)
    )
    return {"items": [{**ticket_metadata(ticket), "reported_at": date, "has_trip": linked}
                      for ticket, date, linked in rows]}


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
        tickets = db.scalars(select(Ticket).where(Ticket.access_label == "support", Ticket.deleted_at.is_(None))
                             .order_by(Ticket.created_at.desc(), Ticket.id))
        items.extend({**ticket_metadata(ticket), "kind": "support", "category": ticket.category,
                      "severity": None, "queue_received_at": ticket.created_at,
                      "assigned_to_me": ticket.assigned_to == account.id,
                      "assignment": "Me" if ticket.assigned_to == account.id else ticket.assigned_to or "Unassigned"}
                     for ticket in tickets)
    return {"items": items}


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


def verified_report_trip(db: Session, ticket: Ticket, report: ReportOriginal | None) -> SourceEvent | None:
    source = REPORT_TRIP_SOURCES.get(ticket.category)
    if not source or not report or not report.trip_id:
        return None
    link = db.get(SourceEvent, (source, ticket.id))
    if (not link or not link.processed_at or link.trip_id != report.trip_id
            or link.payload.get("access_label") != "support"):
        return None
    rider = db.scalar(select(RiderAlias.reference).where(RiderAlias.alias == report.rider_alias))
    trip = db.get(SourceEvent, ("trips", report.trip_id))
    if not rider or not trip or not trip.processed_at or trip.payload.get("rider_id") != rider:
        return None
    return trip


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


@router.post("/chat", dependencies=[Depends(require_same_origin)])
async def case_question(request: Request, body: ChatRequest, account: Account = Depends(current_account),
                        db: Session = Depends(get_db)):
    """Use the same access checks and restricted task list as the workbench."""
    phrase = " ".join(body.question.casefold().split()).rstrip("?!. ")
    if topic := OVERVIEW_QUESTIONS.get(phrase):
        if "support" not in permissions(account):
            raise HTTPException(403, "Access denied")
        return await answer_ticket_overview(db.get_bind(), request.cookies[COOKIE], body.ticket_id, topic)
    case = assigned_case(db, account, body.ticket_id)
    return await support_result(request, db, case, body.question, actor_id=account.id, chat=True,
                                previous_topic=body.previous_topic)
