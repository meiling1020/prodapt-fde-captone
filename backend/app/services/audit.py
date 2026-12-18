"""Record read denials and present existing audit records in a common format."""

import logging
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from uuid import NAMESPACE_URL, uuid5

from sqlalchemy import case, func, literal, select, union_all
from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, aliased

from ..models import (AccessAudit, ActionAudit, ActionProposal, AuditEvent, LicenceApproval, LicenceRejection,
                      Refund, ReportOriginal,
                      RevealAudit, SafetyQueueItem, SafetySeverityChange, SourceEvent, StoredTrip, Ticket, TicketAssignmentAudit,
                      ToolAudit, TraceEvent)
from .evidence.geography import registered_city
from .operations.windows import Window, display_zone, window_start

LOG = logging.getLogger(__name__)
REPORTING_CITIES = ("Bengaluru", "NYC")


def record_access_denial(db: Session, resource: str, reason: str, actor_id: str | None = None) -> None:
    # Call this at a read boundary, with no pending business writes or request-supplied references.
    db.add(AccessAudit(actor_id=actor_id, event="access_denied", resource=resource, reason=reason,
                       occurred_at=datetime.now(timezone.utc).isoformat()))
    db.commit()


def trace_event(stage: str, outcome: str, *, occurred_at: str | None = None, **fields) -> dict:
    return dict(stage=stage, outcome=outcome, occurred_at=occurred_at or datetime.now(timezone.utc).isoformat(), **fields)


def store_traces(engine, entries: list[dict]) -> None:
    if not entries:
        return
    # Observability writes have their own short transaction, after the business operation.
    try:
        with Session(engine) as db, db.begin():
            db.execute(insert(TraceEvent).on_conflict_do_nothing(), entries)
    except SQLAlchemyError:
        LOG.warning("Trace storage unavailable")


def model_traces(ticket_id: str, guidance) -> list[dict]:
    entries = [trace_event("model", attempt.outcome, ticket_id=ticket_id, provider=attempt.provider,
                           duration_ms=attempt.duration_ms, tokens=attempt.tokens, cost_microusd=attempt.cost_microusd)
               for attempt in guidance.attempts]
    if guidance.mode == "rules_only" or not entries:
        entries.append(trace_event("model", "fallback" if guidance.mode == "rules_only" else "accepted",
                                   ticket_id=ticket_id, provider=guidance.mode))
    return entries


def audit_feed(db: Session, limit: int, ticket_id: str | None = None, *,
               area: str | None = None, actor_id: str | None = None, event: str | None = None,
               outcome: str | None = None, day: str | None = None, local_day: bool = False,
               source: str | None = None) -> list[dict]:
    """Return recent safe event metadata. Each source keeps its own write path and history."""
    denial_prefix = "access_denied:"
    denied_ticket = AuditEvent.event.startswith(denial_prefix, autoescape=True)
    entries = union_all(
        select(literal("access").label("source"), AccessAudit.id, AccessAudit.occurred_at,
               AccessAudit.actor_id, AccessAudit.event, AccessAudit.resource,
               literal("denied").label("outcome"), AccessAudit.reason,
               literal(None).label("ticket_id"), literal(None).label("action_id"), literal(None).label("review_id")),
        select(literal("ticket"), AuditEvent.id, AuditEvent.occurred_at, AuditEvent.actor_id,
               case((denied_ticket, "access_denied"), else_=AuditEvent.event), literal("ticket"),
               case((denied_ticket, "denied"), else_="recorded"),
               case((denied_ticket, func.substr(AuditEvent.event, len(denial_prefix) + 1)), else_=None),
               AuditEvent.ticket_id, literal(None), literal(None)),
        select(literal("severity"), SafetySeverityChange.id, SafetySeverityChange.occurred_at,
               SafetySeverityChange.actor_id, literal("safety_severity_changed"), literal("safety_queue"),
               literal("recorded"), func.coalesce(SafetySeverityChange.previous_severity, "Unclassified")
               + literal(" → ") + SafetySeverityChange.severity + literal(" · ")
               + func.replace(SafetySeverityChange.reason, "_", " "),
               SafetySeverityChange.ticket_id, literal(None), literal(None)),
        select(literal("assignment"), TicketAssignmentAudit.id, TicketAssignmentAudit.occurred_at,
               TicketAssignmentAudit.actor_id, literal("ticket_assignment_changed"), literal("ticket"),
               literal("recorded"), func.coalesce(TicketAssignmentAudit.previous_assignee, "Unassigned")
               + literal(" → ") + TicketAssignmentAudit.assignee,
               TicketAssignmentAudit.ticket_id, literal(None), literal(None)),
        select(literal("tool"), ToolAudit.id, ToolAudit.occurred_at, ToolAudit.actor_id,
               ToolAudit.tool, literal("tool"), case((ToolAudit.allowed, "allowed"), else_="denied"),
               case((ToolAudit.allowed, None), else_="tool_read_unavailable"),
               literal(None), literal(None), literal(None)),
        select(literal("action"), ActionAudit.id, ActionAudit.occurred_at, ActionAudit.actor_id,
               ActionAudit.event, literal("action"),
               case((ActionAudit.event.endswith("_denied", autoescape=True), "denied"), else_="recorded"),
               ActionAudit.reason, ActionProposal.ticket_id, ActionAudit.action_id, literal(None))
        .join_from(ActionAudit, ActionProposal, ActionAudit.action_id == ActionProposal.id, isouter=True),
        select(literal("reveal"), RevealAudit.id, RevealAudit.occurred_at, RevealAudit.actor_id,
               literal("reveal"), RevealAudit.field, RevealAudit.outcome, RevealAudit.purpose,
               literal(None), literal(None), literal(None)),
        select(literal("compliance"), LicenceApproval.id, LicenceApproval.approved_at,
               LicenceApproval.approved_by, literal("licence_review_approved"), literal("licence_review"),
               literal("recorded"), literal(None), literal(None), literal(None), LicenceApproval.review_id),
        select(literal("compliance_rejection"), LicenceRejection.id, LicenceRejection.rejected_at,
               LicenceRejection.rejected_by, literal("licence_review_rejected"), literal("licence_review"),
               literal("recorded"), literal(None), literal(None), literal(None), LicenceRejection.review_id),
    ).subquery()
    history = select(entries, literal(None).label("incident_id"), literal(None).label("duration_ms"),
                     literal(None).label("provider"), literal(None).label("tokens"), literal(None).label("cost_microusd"))
    telemetry = select(literal("trace"), TraceEvent.id, TraceEvent.occurred_at, literal(None), TraceEvent.stage,
                       literal("operations"), TraceEvent.outcome, literal(None), TraceEvent.ticket_id,
                       literal(None), literal(None),
                       TraceEvent.incident_id, TraceEvent.duration_ms, TraceEvent.provider, TraceEvent.tokens,
                       TraceEvent.cost_microusd)
    rows = union_all(history, telemetry).subquery()
    # Classify the workflow from persisted metadata, including events created outside the UI.
    c = rows.c
    workflow = case(
        ((c.source == "action") | (c.resource == "proposal_details"), "Approvals"),
        # Tool rows store the operation in event and use the generic resource "tool".
        (c.resource.startswith("licence") |
         ((c.source == "tool") & c.event.in_(("licence_ocr", "driver_profile"))), "Licence reviews"),
        (c.resource == "audit", "Audit"),
        (c.resource.startswith("driver_", autoescape=True), "Driver records"),
        (c.event == "report_received", "Rider report"),
        ((c.resource == "incidents") | c.incident_id.is_not(None) | c.event.in_(("correlation", "event_ingestion")), "Incidents"),
        (c.source.in_(("ticket", "assignment", "tool", "reveal")) |
         c.resource.in_(("support_ticket", "ticket_assignment", "ticket_reply", "ticket_policy",
                         "safety_queue", "safety_report", "policy_pdf_search")) |
         c.event.in_(("dispute_analysis", "route_analysis", "support_chat", "model")), "Workbench"),
        else_="System",
    )
    query = select(rows, workflow.label("area"))
    if db.info.get("region"):
        from ..security.regions import ticket_scope
        query = query.where(c.ticket_id.is_not(None), ticket_scope(db, c.ticket_id))
    if day and local_day:
        start = datetime.fromisoformat(day).replace(tzinfo=display_zone(db.info.get("region")))
        # Convert both local midnights independently for 23- and 25-hour days.
        occurred = func.julianday(c.occurred_at)
        query = query.where(occurred >= func.julianday(start.isoformat()),
                            occurred < func.julianday((start + timedelta(days=1)).isoformat()))
        day = None
    for column, value in ((c.ticket_id, ticket_id), (workflow, area), (c.actor_id, actor_id),
                          (c.outcome, outcome), (func.date(c.occurred_at), day), (c.source, source)):
        if value:
            query = query.where(column == value)
    if event:
        query = query.where(c.event.contains(event.lower().replace(" ", "_"), autoescape=True))
    result = []
    for row in db.execute(query.order_by(rows.c.occurred_at.desc(), rows.c.source, rows.c.id.desc()).limit(limit)).mappings():
        # Use the trusted persisted ticket ID so intake and actions share a trace across requests.
        trace_id = str(uuid5(NAMESPACE_URL, f"ride-desk/ticket/{row['ticket_id']}")) if row["ticket_id"] else None
        result.append(dict(row) | {"trace_id": trace_id})
    return result


def city_metrics(db: Session, window: Window, end: datetime) -> list[dict]:
    """Count tickets created in the window and their currently effective refunds."""
    refunded = select(ActionProposal.ticket_id).join(Refund, Refund.action_id == ActionProposal.id).where(
        Refund.reversed_at.is_(None)).distinct().subquery()
    cities: dict[str, dict] = {}
    # Each NYC trip has a unique source row. Group by registered city in SQLite.
    registered = registered_city(StoredTrip.provenance).correlate(StoredTrip).scalar_subquery()
    query = (
        select(registered, func.count(Ticket.id), func.count(refunded.c.ticket_id))
        .select_from(Ticket)
        .outerjoin(ReportOriginal, ReportOriginal.ticket_id == Ticket.id)
        .outerjoin(StoredTrip, StoredTrip.id == ReportOriginal.trip_id)
        .outerjoin(refunded, refunded.c.ticket_id == Ticket.id).group_by(registered)
    )
    # Ordinary imported contacts live in the event ledger. Safety intake and
    # promoted disputes already have Workbench rows, sometimes under allocated IDs.
    dispute = aliased(SourceEvent)
    promoted = select(func.coalesce(dispute.payload["source_reference"].as_string(),
                                    dispute.reference)).where(dispute.source == "disputes")
    ref = SourceEvent.reference
    canonical = case((ref.startswith("C-"), literal("TKT-") + func.substr(ref, 3)), else_=ref)
    imported = (
        select(registered, func.count(), literal(0))
        .select_from(SourceEvent)
        .outerjoin(StoredTrip, StoredTrip.id == SourceEvent.trip_id)
        .where(SourceEvent.source == "tickets", SourceEvent.processed_at.is_not(None),
               SourceEvent.payload["access_label"].as_string().is_(None),
               SourceEvent.payload["workbench_id"].as_string().is_(None),
               canonical.not_in(promoted), canonical.not_in(select(Ticket.id)))
        .group_by(registered)
    )
    start = window_start(window, end)
    if start is not None:
        def in_window(timestamp):
            created = func.julianday(timestamp)
            return (created >= func.julianday(start.isoformat())) & (created < func.julianday(end.isoformat()))

        query = query.where(in_window(Ticket.created_at))
        imported = imported.where(in_window(SourceEvent.event_time))
    for city, contacts, refunds in db.execute(union_all(query, imported)):
        # Fixture cities identify policy scopes and must not become operational labels.
        name = city if city in REPORTING_CITIES else "Unknown"
        totals = cities.setdefault(name, {"city": name, "contacts": 0, "refunded_tickets": 0})
        totals["contacts"] += contacts
        totals["refunded_tickets"] += refunds
    for totals in cities.values():
        totals["refund_rate"] = totals["refunded_tickets"] / totals["contacts"]

    return [cities[name] for name in sorted(cities)]


def audit_metrics(db: Session, window: Window = "all") -> dict:
    """Only the city cohort is windowed. Health and usage remain database-wide."""
    pending, oldest = db.execute(select(func.count(), func.min(SourceEvent.received_at))
                                 .where(SourceEvent.processed_at.is_(None))).one()
    latest = db.scalar(select(func.max(SourceEvent.processed_at)))
    errors = db.scalar(select(func.count()).where(TraceEvent.stage == "event_ingestion", TraceEvent.outcome == "error"))
    safety_ms = db.scalar(select(func.avg((func.julianday(SafetyQueueItem.queue_received_at)
                                          - func.julianday(SafetyQueueItem.validated_at)) * 86_400_000)))
    first_resolution = (select(ActionProposal.ticket_id, func.min(ActionAudit.occurred_at).label("at"))
                        .join(ActionAudit, ActionAudit.action_id == ActionProposal.id)
                        .where(ActionAudit.event == "verified").group_by(ActionProposal.ticket_id).subquery())
    resolution_ms = db.scalar(select(func.avg((func.julianday(first_resolution.c.at)
                                               - func.julianday(Ticket.created_at)) * 86_400_000))
                              .join_from(Ticket, first_resolution, Ticket.id == first_resolution.c.ticket_id))
    models = [{"provider": provider, "outcome": outcome, "count": count, "tokens": tokens,
               "estimated_cost_usd": str(Decimal(cost).scaleb(-6)) if cost is not None else None}
              for provider, outcome, count, tokens, cost in db.execute(
                  select(TraceEvent.provider, TraceEvent.outcome, func.count(), func.sum(TraceEvent.tokens),
                         func.sum(TraceEvent.cost_microusd)).where(TraceEvent.stage == "model")
                  .group_by(TraceEvent.provider, TraceEvent.outcome).order_by(TraceEvent.provider, TraceEvent.outcome))]
    return {"cities": city_metrics(db, window, datetime.now(timezone.utc)), "pipeline": {
        "pending": pending, "oldest_pending_seconds": max(0, int((datetime.now(timezone.utc) - datetime.fromisoformat(oldest)).total_seconds())) if oldest else None,
        "last_published_at": latest, "storage_errors": errors,
    }, "mean_safety_receipt_ms": max(0, round(safety_ms)) if safety_ms is not None else None,
        "mean_first_resolution_ms": max(0, round(resolution_ms)) if resolution_ms is not None else None, "models": models}
