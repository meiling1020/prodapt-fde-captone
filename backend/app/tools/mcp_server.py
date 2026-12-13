"""Local MCP tools. Each connection belongs to one backend-selected assignment."""

import json
from contextlib import asynccontextmanager
from datetime import datetime, timezone

from anyio import to_thread
from fastapi import HTTPException
from mcp import types
from mcp.server.lowlevel import Server
from mcp.shared.memory import create_connected_server_and_client_session
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from ..services.fares import balance, demo_records, tariff
from ..services.ingest import evidence
from ..services.routes import reconstruct
from ..services.search import fare_source, policy_search
from ..models import Case, DriverReview, ReportOriginal, RiderAlias, SourceEvent, ToolAudit
from ..security.access import digest, permissions, session_account
from ..security.scopes import TASKS, ToolRead, ToolScope, permits_read

DEMO = demo_records()

TOOLS = {
    "policy_search": "Find verified fare clauses applicable to the assigned case.",
    "trip_summary": "Read coarse pickup and drop-off zones and trip duration.",
    "gps_consistency": "Check for implausible speed between consecutive GPS samples.",
    "route_summary": "Read distance, duration and GPS quality without coordinates.",
    "fare_breakdown": "Read the fare estimate and billed components.",
    "payment_status": "Read payment states and amounts without payment identifiers.",
    "driver_profile": "Read the assigned compliance profile's document count.",
}
DENIED = "Tool read unavailable"


def binding(db, account, agent, task, case_id):
    """Rebuild the authorised scope from current records, never from tool arguments."""
    if task not in TASKS:
        raise PermissionError
    specialist, grant, _ = TASKS[task]
    if agent != specialist or grant not in permissions(account):
        raise PermissionError
    if task == "licence_review":
        review = db.get(DriverReview, case_id)
        if not review or review.assigned_to != account.id:
            raise PermissionError
        version = digest(json.dumps([review.driver_id, review.evidence_version, review.document_count]))
        return ToolScope(case_id=case_id, task=task, assigned_to=account.id, workspace="compliance",
                         driver_id=review.driver_id, evidence_version=version)

    case = db.get(Case, case_id)
    if (task not in ("fare_dispute", "gps_investigation") or not case
            or case.assigned_to != account.id or case.access_label != "support"
            or case.category != "fare_dispute"):
        raise PermissionError
    link = db.execute(select(ReportOriginal.trip_id, RiderAlias.reference)
                      .join(RiderAlias, RiderAlias.alias == ReportOriginal.rider_alias)
                      .where(ReportOriginal.case_id == case_id)).one_or_none()
    if not link or not link.trip_id:
        raise PermissionError
    if case_id == "C-101":
        if (link.trip_id, link.reference) != ("T-101", "R-101"):
            raise PermissionError
        version = "v1"
    else:
        # A typed trip number on a report is not proof of an evidence link.
        dispute = db.get(SourceEvent, ("disputes", case_id))
        trip = db.get(SourceEvent, ("trips", link.trip_id))
        if (not dispute or not trip or not dispute.processed_at or not trip.processed_at
                or dispute.trip_id != link.trip_id or trip.payload["rider_id"] != link.reference
                or dispute.payload.get("access_label") != "support"):
            raise PermissionError
        # A newly published point or correction invalidates the previous snapshot.
        hashes = db.scalars(select(SourceEvent.fingerprint).where(
            SourceEvent.trip_id == link.trip_id, SourceEvent.processed_at.is_not(None),
            SourceEvent.source.in_(("trips", "traces", "points", "fares", "payments"))
        ).order_by(SourceEvent.source, SourceEvent.reference))
        fare = db.get(SourceEvent, ("fares", link.trip_id))
        policy = db.get(SourceEvent, ("policies", fare.payload["policy_id"])) if fare and fare.processed_at else None
        policy_hash = policy.fingerprint if policy and policy.processed_at else ""
        version = digest(dispute.fingerprint + policy_hash + "".join(hashes))
    return ToolScope(case_id=case_id, task=task, assigned_to=account.id, workspace="support",
                     trip_id=link.trip_id, evidence_version=version)


def project(db, scope, name):
    """Select approved fields only. Missing evidence never falls back to another case."""
    if name == "policy_search":
        return policy_search(db, scope)
    if name == "driver_profile":
        return {"document_count": db.get(DriverReview, scope.case_id).document_count}
    if scope.case_id == "C-101":
        if name == "gps_consistency":
            return {"status": "consistent"}
        return DEMO[name]

    trip = db.get(SourceEvent, ("trips", scope.trip_id)).payload
    if name == "trip_summary":
        return {k: trip[k] for k in ("pickup_zone", "dropoff_zone", "trip_time", "currency", "final_fare")}
    if name in ("route_summary", "gps_consistency"):
        plan = db.get(SourceEvent, ("traces", scope.trip_id))
        if plan and plan.processed_at:
            _, points = evidence(db, "points", scope.trip_id)
            route = reconstruct(trip, plan.payload, points)
            if name == "gps_consistency":
                # Recheck published legs inside the restricted processor. No points leave it.
                return {"status": "implausible_speed" if route.gps_jump else "consistent"}
            return route.summary()
    elif name == "fare_breakdown":
        fare = db.get(SourceEvent, ("fares", scope.trip_id))
        if fare and fare.processed_at:
            policy = db.get(SourceEvent, ("policies", fare.payload["policy_id"]))
            if policy and policy.processed_at:
                return tariff(trip, fare.payload, policy.payload)
    elif name == "payment_status":
        _, events = evidence(db, "payments", scope.trip_id)
        if events:
            rows = [{k: row[k] for k in ("status", "amount", "currency")} for row in events]
            return {"events": rows, **balance(events, trip["currency"])}
    else:
        raise PermissionError
    return {"status": "needs_review"}


@asynccontextmanager
async def connect(engine, session_token, *, agent, task, case_id):
    """Trusted backend entry point. Only the MCP client and safe arguments reach the task."""
    token_hash = digest(session_token)
    with Session(engine) as db:
        account = session_account(db, token_hash)
        scope = binding(db, account, agent, task, case_id)
    args = {"case_id": case_id, "evidence_version": scope.evidence_version}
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
            keys = inputs(name)
            return {"type": "object", "properties": {k: {"type": "string"} for k in keys},
                    "required": list(keys), "additionalProperties": False}

        return [types.Tool(name=name, description=description, inputSchema=schema(name),
                           annotations=types.ToolAnnotations(readOnlyHint=True, destructiveHint=False))
                for name, description in TOOLS.items() if name in TASKS[task][2]]

    def read(name, arguments):
        actor, result = None, None
        with Session(engine) as db, db.begin():
            try:
                user = session_account(db, token_hash)
                actor = user.id
                current = binding(db, user, agent, task, case_id)
                if name not in TOOLS or arguments != inputs(name) or current != scope:
                    raise PermissionError
                request = ToolRead(tool=name, driver_id=current.driver_id, **arguments)
                if not permits_read(user, agent, current, request):
                    raise PermissionError
                candidate = project(db, current, name)
                if name == "policy_search" and "policy" in candidate:
                    # Recheck the live session and source after potentially slow ranking.
                    with Session(engine) as fresh:
                        live = session_account(fresh, token_hash)
                        if binding(fresh, live, agent, task, case_id) != scope:
                            raise PermissionError
                        source = fare_source(fresh, scope)
                        if (not source or source[0] != candidate["policy"]
                                or set(source[1]) != set(candidate["citations"])):
                            raise PermissionError
                result = candidate
            except (HTTPException, PermissionError, ValueError, KeyError, TypeError):
                pass
            db.add(ToolAudit(actor_id=actor, tool=name if name in TOOLS else "unknown",
                             occurred_at=datetime.now(timezone.utc).isoformat(), allowed=result is not None))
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
