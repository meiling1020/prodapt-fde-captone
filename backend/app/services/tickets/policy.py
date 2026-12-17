"""Scope and retrieve reviewed policy for a currently assigned ticket."""

from datetime import datetime

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ...models import Account, ReportOriginal, RiderAlias, SafetyQueueItem, SourceEvent, Ticket
from ...settings import settings
from ...security.access import assigned_case, permissions
from ...tools.mcp_server import binding
from ..audit import record_access_denial
from ..evidence import policy_pdfs
from ..evidence.geography import trip_city
from .intake import REPORT_TRIP_SOURCES


SUPPORT_POLICY_QUERIES = {
    "fare_dispute": ("fare", "verified detour overcharge prior corrections refund cap refundable balance"),
    "route": ("fare", "distance excess GPS quality sampling coverage route deviation"),
    "payment": ("payment", "duplicate capture evidence distinct settled transactions"),
    "lost_item": ("lost_item", "masked driver contact relay lost property"),
}
SAFETY_POLICY_QUERIES = {
    "S1": "critical immediate danger restricted human queue validated intake",
    "S2": "serious incident after reaching safety human review",
    "S3": "concerning driving completed trip medium review",
    "S4": "follow up no new risk existing safety ticket low",
}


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


def ticket_policy_scope(db: Session, account: Account, ticket_id: str):
    """Derive retrieval inputs from verified records without reading a narrative for ranking."""
    case = db.get(Ticket, ticket_id)
    if case and case.access_label == "safety" and "safety_team" in permissions(account):
        try:
            binding(db, account, "safety", "safety_review", ticket_id)
        except PermissionError:
            record_access_denial(db, "ticket_policy", "assignment_check_failed", account.id)
            raise HTTPException(404, "Record unavailable") from None
        queued = db.get(SafetyQueueItem, ticket_id)
        query = SAFETY_POLICY_QUERIES.get(queued.severity, "ambiguous safety concerns unknown facts human review")
        # Safety policy is global and applies at validated intake, including without a trip.
        return None, "safety", queued.validated_at, query

    case = assigned_case(db, account, ticket_id)
    spec = SUPPORT_POLICY_QUERIES.get(case.category)
    if spec is None:
        return None
    category, query = spec
    report = db.get(ReportOriginal, ticket_id)
    trip = verified_report_trip(db, case, report)
    city = trip_city(db, trip.payload["provenance"]) if trip else None
    if category == "lost_item":
        return (city, category, report.reported_at, query) if report else None
    if not trip or not city:
        return None
    if category == "payment":
        payment = db.scalar(select(SourceEvent).where(
            SourceEvent.source == "payments", SourceEvent.trip_id == trip.reference,
            SourceEvent.processed_at.is_not(None), SourceEvent.event_time.is_not(None),
            SourceEvent.payload["status"].as_string().in_(("pending", "failed", "settled")),
        ).order_by(SourceEvent.event_time.desc(), SourceEvent.reference).limit(1))
        if payment is None:
            return None
        if payment.payload.get("status") == "pending":
            query = "pending authorisation hold reserved funds settled capture"
        elif payment.payload.get("status") == "failed":
            query = "uncertain settlement processor status manual review"
        return city, category, payment.event_time, query
    return city, category, trip.payload["pickup_time"], query


def resolve_ticket_policy(scope):
    if scope is None:
        return None
    city, category, timestamp, _ = scope
    try:
        event_at = datetime.fromisoformat(timestamp)
    except (TypeError, ValueError):
        return None
    return policy_pdfs.applicable(policy_pdfs.CORPUS, city, category, event_at) if event_at.utcoffset() is not None else None


def meets_policy_threshold(citation: dict) -> bool:
    score = citation.get("retrieval_score")
    return type(score) in (float, int) and settings.threshold <= score <= 1


def find_ticket_policy(engine, scope):
    doc = resolve_ticket_policy(scope)
    if doc is None:
        return {"status": "needs_review", "citations": []}, None
    result = policy_pdfs.lookup(policy_pdfs.index_path(engine.url.database), policy_pdfs.CORPUS, doc, scope[3])
    citations = result["citations"][:1]
    return {**result, "citations": citations, "minimum_relevance": settings.threshold,
            "meets_threshold": bool(citations and meets_policy_threshold(citations[0]))}, doc
