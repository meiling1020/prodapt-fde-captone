"""Local MCP tools. Each connection belongs to one backend-selected assignment."""

import json
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from decimal import Decimal

from anyio import to_thread
from fastapi import HTTPException
from mcp import types
from mcp.server.lowlevel import Server
from mcp.shared.memory import create_connected_server_and_client_session
from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from . import licence_documents, safety_review
from ..services.evidence.fares import balance, tariff
from ..services.evidence.geography import coarse_zone, trip_city
from ..services.evidence.routes import reconstruct
from ..services.evidence.search import fare_source, policy_search
from ..services.operations.ingest import evidence
from ..models import Ticket, DriverReview, Refund, ReportOriginal, RiderAlias, Role, SafetyQueueItem, SourceEvent, ToolAudit
from ..security.access import digest, permissions, session_account
from ..security.scopes import TASKS, ToolRead, ToolScope, permits_read

TOOLS = {
    "ticket_summary": "Read the selected Support ticket's title, category, status and assignment.",
    "policy_search": "Find verified fare clauses applicable to the assigned case.",
    "trip_summary": "Read coarse pickup and drop-off zones and trip duration.",
    "gps_consistency": "Check implausible GPS legs and their movement pattern.",
    "route_summary": "Read distance, duration and GPS quality without coordinates.",
    "fare_breakdown": "Read the fare estimate and billed components.",
    "payment_status": "Read payment states and amounts without payment identifiers.",
    "classify_safety_report": "Re-evaluate deterministic severity and routing deadline.",
    "get_safety_policy": "Read the applicable local safety policy and review steps.",
    "get_safety_case_status": "Read queue receipt, routing deadline and human acknowledgement.",
    "driver_profile": "Read approved document references for the assigned compliance review.",
    "licence_ocr": "Read the protected expiry and token from a reviewed synthetic licence.",
}
DENIED = "Tool read unavailable"


def binding(db, account, agent, task, ticket_id):
    """Rebuild the authorised scope from current records, never from tool arguments."""
    if task not in TASKS:
        raise PermissionError
    specialist, grant, _ = TASKS[task]
    if agent != specialist or grant not in permissions(account):
        raise PermissionError
    if task == "licence_review":
        review = db.get(DriverReview, ticket_id)
        if account.role != Role.ADMIN or not review or review.assigned_to != account.id:
            raise PermissionError
        records = [tuple(row) for row in licence_documents.evidence_records(db, ticket_id)]
        version = digest(json.dumps([review.driver_id, review.evidence_version, review.document_count, records]))
        return ToolScope(ticket_id=ticket_id, task=task, assigned_to=account.id, workspace="compliance",
                         driver_id=review.driver_id, evidence_version=version,
                         document_ids=tuple(ref for ref, _, _ in records))

    case = db.get(Ticket, ticket_id)
    if not case or case.deleted_at:
        raise PermissionError
    if task == "ticket_overview":
        # Admin oversight can see ordinary metadata. It never grants trip, payment or narrative access.
        if case.access_label != "support" or (account.role != Role.ADMIN and case.assigned_to != account.id):
            raise PermissionError
        version = digest(json.dumps([case.category, case.status, case.assigned_to]))
        return ToolScope(ticket_id=ticket_id, task=task, assigned_to=account.id, workspace="support",
                         evidence_version=version)
    if task == "safety_review":
        if (account.role != Role.ADMIN or case.access_label != "safety"
                or case.assigned_to != account.id):
            raise PermissionError
        queued, original = db.get(SafetyQueueItem, ticket_id), db.get(ReportOriginal, ticket_id)
        if not queued or not original:
            raise PermissionError
        return ToolScope(ticket_id=ticket_id, task=task, assigned_to=account.id, workspace="safety",
                         evidence_version=safety_review.evidence_version(queued, original))
    categories = {
        "fare_dispute": ("fare_dispute",),
        "route_complaint": ("route",),
        "fraud_review": ("fare_dispute", "route"),
    }
    if (case.category not in categories.get(task, ())
            or case.assigned_to != account.id or case.access_label != "support"):
        raise PermissionError
    link = db.execute(select(ReportOriginal.trip_id, RiderAlias.reference)
                      .join(RiderAlias, RiderAlias.alias == ReportOriginal.rider_alias)
                      .where(ReportOriginal.ticket_id == ticket_id)).one_or_none()
    if not link or not link.trip_id:
        raise PermissionError
    # A typed trip number on a report is not proof of an evidence link.
    dispute = db.get(SourceEvent, ("disputes", ticket_id))
    trip = db.get(SourceEvent, ("trips", link.trip_id))
    if (not dispute or not trip or not dispute.processed_at or not trip.processed_at
            or dispute.trip_id != link.trip_id or trip.payload.get("rider_id") != link.reference
            or dispute.payload.get("access_label") != "support"):
        raise PermissionError
    # A newly published point or correction invalidates the previous snapshot.
    sources = ("trips", "traces", "points")
    route_only = case.category == "route"
    if not route_only:
        sources += ("fares", "payments")
    hashes = db.scalars(select(SourceEvent.fingerprint).where(
        SourceEvent.trip_id == link.trip_id, SourceEvent.processed_at.is_not(None),
        SourceEvent.source.in_(sources)
    ).order_by(SourceEvent.source, SourceEvent.reference))
    if route_only:
        return ToolScope(ticket_id=ticket_id, task=task, assigned_to=account.id, workspace="support",
                         trip_id=link.trip_id, evidence_version=digest(dispute.fingerprint + "".join(hashes)))
    fare = db.get(SourceEvent, ("fares", link.trip_id))
    policy = db.get(SourceEvent, ("policies", fare.payload["policy_id"])) if fare and fare.processed_at else None
    policy_hash = policy.fingerprint if policy and policy.processed_at else ""
    effects = db.execute(select(Refund.id, Refund.reversed_at).where(
        Refund.trip_id == link.trip_id).order_by(Refund.id)).all()
    # A simulator credit or reversal changes the evidence available to Support.
    effect_state = json.dumps([list(row) for row in effects]) if effects else ""
    version = digest(dispute.fingerprint + policy_hash + "".join(hashes) + effect_state)
    return ToolScope(ticket_id=ticket_id, task=task, assigned_to=account.id, workspace="support",
                     trip_id=link.trip_id, evidence_version=version)


def project(db, scope, name, routes):
    """Select approved fields only. Missing evidence never falls back to another case."""
    if name == "ticket_summary":
        case = db.get(Ticket, scope.ticket_id)
        return {"title": case.title, "category": case.category, "status": case.status,
                "assignment": case.assigned_to or "Unassigned"}
    # Reuse only measured aggregates after the latest access and version checks.
    key = (scope.assigned_to, scope.ticket_id, scope.trip_id, scope.evidence_version)
    route = routes.get(key)
    if name == "policy_search":
        return policy_search(db, scope, route)
    if scope.task == "safety_review":
        return safety_review.projection(db, scope.ticket_id, name)
    if name == "driver_profile":
        result = {"document_count": db.get(DriverReview, scope.ticket_id).document_count}
        if scope.document_ids:
            result["documents"] = [{"document_id": ref, "slot": slot}
                                   for ref, slot, _ in licence_documents.evidence_records(db, scope.ticket_id)]
        return result
    trip = db.get(SourceEvent, ("trips", scope.trip_id)).payload
    if name == "trip_summary":
        city = trip_city(db, trip["provenance"])
        summary = {k: trip[k] for k in ("trip_time", "currency", "final_fare")}
        summary.update({key: coarse_zone(db, city, trip[key]) for key in ("pickup_zone", "dropoff_zone")})
        return dict(summary, fixture=trip["provenance"].startswith("fixture:"))
    if name in ("route_summary", "gps_consistency"):
        if route is None:
            plan = db.get(SourceEvent, ("traces", scope.trip_id))
            if plan and plan.processed_at:
                _, points = evidence(db, "points", scope.trip_id)
                route = reconstruct(trip, plan.payload, points)
                routes[key] = route
        if route is None:
            return {"status": "needs_review"}
        if name == "gps_consistency":
            signals = {"implausible_legs": route.implausible_legs}
            if route.jump_pattern:
                signals["pattern"] = route.jump_pattern
            return signals
        return route.summary()
    elif name == "fare_breakdown":
        fare = db.get(SourceEvent, ("fares", scope.trip_id))
        if fare and fare.processed_at:
            policy = db.get(SourceEvent, ("policies", fare.payload["policy_id"]))
            if policy and policy.processed_at:
                return tariff(trip, fare.payload, policy.payload)
    elif name == "payment_status":
        _, events = evidence(db, "payments", scope.trip_id)
        rows = [{k: row[k] for k in ("status", "amount", "currency")} for row in events]
        projection = balance(events, trip["currency"])
        if "settled" in projection:
            settled = next(row for row in events if row["status"] == "settled")
            cents = db.scalar(select(func.sum(Refund.amount_cents)).where(
                Refund.trip_id == scope.trip_id, Refund.payment_id == settled["payment_id"],
                Refund.currency == trip["currency"], Refund.reversed_at.is_(None))) or 0
            credit = Decimal(cents) / 100
            projection["previous_corrections"] = str(Decimal(projection["previous_corrections"]) + credit)
            projection["remaining"] = str(max(Decimal(0), Decimal(projection["remaining"]) - credit))
        return {"events": rows, **projection}
    else:
        raise PermissionError
    return {"status": "needs_review"}


@asynccontextmanager
async def connect(engine, session_token, *, agent, task, ticket_id, routes=None):
    """Trusted backend entry point. Only the MCP client and safe arguments reach the task."""
    if routes is None:
        routes = {}
    token_hash = digest(session_token)
    def load_scope():
        with Session(engine) as db:
            account = session_account(db, token_hash)
            return binding(db, account, agent, task, ticket_id)

    scope = await to_thread.run_sync(load_scope)
    args = {"ticket_id": ticket_id, "evidence_version": scope.evidence_version}
    if scope.trip_id:
        args["trip_id"] = scope.trip_id
    # Session-local handlers isolate simultaneous specialists without a network port.
    server = Server("ride-desk")

    def inputs(name):
        # Policy lookup uses the server's case link. A caller cannot choose a trip.
        return {k: v for k, v in args.items() if name != "policy_search" or k != "trip_id"}

    @server.list_tools()
    async def list_tools():
        def schema(name):
            keys = list(inputs(name))
            if name == "licence_ocr":
                keys.append("document_id")
            return {"type": "object", "properties": {k: {"type": "string"} for k in keys},
                    "required": list(keys), "additionalProperties": False}

        return [types.Tool(name=name, description=description, inputSchema=schema(name),
                           annotations=types.ToolAnnotations(readOnlyHint=True, destructiveHint=False))
                for name, description in TOOLS.items() if name in TASKS[task][2]]

    def read(name, arguments):
        actor, result = None, None
        with Session(engine) as db:
            try:
                user = session_account(db, token_hash)
                actor = user.id
                current = binding(db, user, agent, task, ticket_id)
                expected = inputs(name)
                if name == "licence_ocr" and isinstance(arguments, dict):
                    expected["document_id"] = arguments.get("document_id")
                if name not in TOOLS or arguments != expected or current != scope:
                    raise PermissionError
                request = ToolRead(tool=name, driver_id=current.driver_id, **arguments)
                if not permits_read(user, agent, current, request):
                    raise PermissionError
                if name == "licence_ocr":
                    original = licence_documents.load_document(db, current.ticket_id, request.document_id)
                    # Close the read transaction before the local OCR process runs.
                    db.rollback()
                    candidate = licence_documents.evaluate(original)
                    live = session_account(db, token_hash)
                    if binding(db, live, agent, task, ticket_id) != scope:
                        raise PermissionError
                    licence_documents.load_document(db, current.ticket_id, request.document_id)
                else:
                    candidate = project(db, current, name, routes)
                if name == "policy_search" and "policy" in candidate:
                    # Check a fresh snapshot without holding a second pooled connection.
                    db.rollback()
                    live = session_account(db, token_hash)
                    if binding(db, live, agent, task, ticket_id) != scope:
                        raise PermissionError
                    source = fare_source(db, scope)
                    if (not source or source[0] != candidate["policy"]
                            or not candidate["citations"] or not set(candidate["citations"]) <= set(source[1])):
                        raise PermissionError
                result = candidate
            except (HTTPException, PermissionError, ValueError, KeyError, TypeError):
                pass
            db.add(ToolAudit(actor_id=actor, tool=name if name in TOOLS else "unknown",
                             occurred_at=datetime.now(timezone.utc).isoformat(), allowed=result is not None))
            db.commit()
        return result

    # Handle the MCP request directly so the SDK cannot echo an untrusted
    # tool name or invalid argument in a warning or validation message.
    async def call_tool(message):
        try:
            result = await to_thread.run_sync(read, message.params.name, message.params.arguments)
        except SQLAlchemyError:
            # A failed audit write also blocks disclosure.
            result = None
        text = DENIED if result is None else json.dumps(result)
        return types.ServerResult(types.CallToolResult(
            content=[types.TextContent(type="text", text=text)],
            structuredContent=result, isError=result is None,
        ))

    server.request_handlers[types.CallToolRequest] = call_tool
    async with create_connected_server_and_client_session(server) as client:
        yield client, args.copy()
