"""Support can recommend a refund only from authorised, consistent reads."""

import asyncio
from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import Decimal
from time import monotonic
from typing import Literal

from fastapi import HTTPException
from fastapi.concurrency import run_in_threadpool
from langgraph.graph import END, START, StateGraph
from langgraph.runtime import Runtime
from langsmith import tracing_context
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session
from typing_extensions import NotRequired, TypedDict

from . import fraud
from ..models import GPSReview, StoredTrip
from ..security.access import digest, session_account
from ..services import generation
from ..services.audit import model_traces, store_traces
from ..services.evidence.fares import FareEvidence, calculate
from ..services.evidence.geography import coarse_zone, trip_city
from ..services.evidence.routes import Route
from ..services.evidence.search import fare_source
from ..tools.mcp_server import binding, connect


FareFollowUp = Literal["higher_fare", "refund", "refund_reason", "policy"]
CURRENCY_SYMBOLS = {"INR": "₹", "USD": "US$"}
PAYMENT_REVIEW_REASONS = {
    "multiple_settlements": "Multiple settlements were recorded. Review the duplicate-charge evidence before proposing a fare refund.",
    "conflicting_payment": "The payment records conflict. Reconcile the settlement and corrections before proposing a fare refund.",
    "settlement_missing": "There is no verified settlement. Check for pending or failed payments before proposing a fare refund.",
    "refundable_balance_missing": "The remaining refundable balance could not be verified.",
}


class EvidenceState(TypedDict):
    ticket_id: str
    route_only: NotRequired[bool]
    trip_id: NotRequired[str]
    evidence_version: NotRequired[str]
    records: NotRequired[dict[str, dict] | None]
    handoff: NotRequired[fraud.GPSRequest]
    finding: NotRequired[fraud.GPSFinding | None]


@dataclass
class EvidenceContext:
    # The token and route cache belong to one request and stay outside graph state.
    engine: Engine = field(repr=False)
    token: str = field(repr=False)
    routes: dict[tuple[str, str, str, str], Route] = field(default_factory=dict, repr=False)


async def read_support_evidence(state: EvidenceState, runtime: Runtime[EvidenceContext]) -> dict:
    context = runtime.context
    ticket_id = state["ticket_id"]
    route_only = state.get("route_only", False)
    task = "route_complaint" if route_only else "fare_dispute"
    names = ("route_summary",) if route_only else (
        "route_summary", "payment_status", "trip_summary", "fare_breakdown", "policy_search",
    )
    async with connect(context.engine, context.token, agent="support", task=task,
                       ticket_id=ticket_id, routes=context.routes) as (client, args):
        records = {}
        for name in names:
            inputs = args if name != "policy_search" else {
                "ticket_id": ticket_id, "evidence_version": args["evidence_version"],
            }
            result = await client.call_tool(name, inputs)
            if result.isError or not result.structuredContent:
                return {"records": None}
            if name == "route_summary" and result.structuredContent.get("gps_jump") is True:
                return {"handoff": fraud.GPSRequest(**args)}
            records[name] = result.structuredContent
            if (name == "route_summary" and (records[name].get("status") == "needs_review"
                                              or Route.from_summary(records[name]).issue)
                    or name == "payment_status" and "settled" not in records[name]):
                break
        return {"records": records, "trip_id": args["trip_id"], "evidence_version": args["evidence_version"]}


def route_after_support(state: EvidenceState) -> str:
    return "investigate_gps" if "handoff" in state else END


async def investigate_gps(state: EvidenceState, runtime: Runtime[EvidenceContext]) -> dict:
    context = runtime.context
    request = state["handoff"]
    try:
        # Start the separate Fraud graph after Support has closed its MCP session.
        async with asyncio.timeout(5):
            tools = connect(context.engine, context.token, agent="fraud", task="fraud_review",
                            ticket_id=request.ticket_id, routes=context.routes)
            return {"finding": await fraud.investigate(tools, request)}
    except Exception:
        # Preserve manual review without returning transport errors.
        return {"finding": None}


builder = StateGraph(EvidenceState, context_schema=EvidenceContext)
builder.add_node(read_support_evidence)
builder.add_node(investigate_gps)
builder.add_edge(START, "read_support_evidence")
builder.add_conditional_edges("read_support_evidence", route_after_support, ["investigate_gps", END])
builder.add_edge("investigate_gps", END)
workflow = builder.compile()


async def collect_evidence(engine: Engine, token: str, ticket_id: str, *, route_only=False) -> EvidenceState:
    # RideDesk records scoped audit events locally.
    with tracing_context(enabled=False):
        return await workflow.ainvoke({"ticket_id": ticket_id, "route_only": route_only},
                                      context=EvidenceContext(engine, token))


def trip_map(db, trip_id):
    """Return approved endpoint zones from a trip whose binding was just checked."""
    trip = db.get(StoredTrip, trip_id)
    if trip is None:
        return {}
    city = trip_city(db, trip.provenance)
    pickup = coarse_zone(db, city, trip.pickup_zone)
    dropoff = coarse_zone(db, city, trip.dropoff_zone)
    return {"trip_map": {"pickup_zone": pickup, "dropoff_zone": dropoff}} if pickup and dropoff else {}


async def answer_ticket_overview(engine, token, ticket_id, topic):
    """Answer ordinary ticket questions using the metadata-only MCP task."""
    try:
        async with connect(engine, token, agent="support", task="ticket_overview", ticket_id=ticket_id) as (client, args):
            result = await client.call_tool("ticket_summary", args)
            facts = result.structuredContent
            if result.isError or not facts:
                raise PermissionError
    except (PermissionError, HTTPException):
        raise HTTPException(404, "Record unavailable") from None
    status = facts["status"].replace("_", " ")
    if topic == "status":
        answer = f"This ticket is {status}."
    elif topic == "assignment":
        answer = f"Assigned to {facts['assignment']}." if facts["assignment"] != "Unassigned" else "This ticket is unassigned."
    else:
        answer = f"{facts['title']} is the recorded ticket title. Its current status is {status}."
    return {"ticket_id": ticket_id, "chat_answer": answer, "evidence": [ticket_id]}


def answer_route_question(result: dict) -> dict:
    answer = result["explanation"]
    if route := result.get("route"):
        answer += f" Measured distance: {route['actual_km']} km. Verified baseline: {route['expected_km']} km."
    return {"ticket_id": result["ticket_id"], "chat_answer": answer, "evidence": result["evidence"]}


async def investigate(engine, token, ticket_id, *, follow_up: FareFollowUp | None = None,
                      use_model: bool = True, route_only: bool = False):
    """Each MCP call rechecks the same assignment and evidence version."""
    deadline = monotonic() + 30
    try:
        evidence = await collect_evidence(engine, token, ticket_id, route_only=route_only)
        if handoff := evidence.get("handoff"):
            return record_gps_review(engine, token, handoff, evidence.get("finding"), route_only=route_only)
        if not (records := evidence.get("records")):
            return needs_review(ticket_id, "Evidence unavailable. Check access and retry.")
        trip_id, evidence_version = evidence["trip_id"], evidence["evidence_version"]
        summary = records["route_summary"]
        if summary.get("status") == "needs_review":
            return needs_review(ticket_id, "There is no verified GPS trace for this trip.")
        route = Route.from_summary(summary)
        if route.issue:
            return needs_review(ticket_id, route.issue)
        if route_only:
            # Recheck the binding before returning the measured route or its coarse map.
            with Session(engine) as db:
                account = session_account(db, digest(token))
                scope = binding(db, account, "support", "route_complaint", ticket_id)
                if (scope.trip_id, scope.evidence_version) != (trip_id, evidence_version):
                    raise PermissionError
                zones = trip_map(db, trip_id)
            summary = ("The measured route exceeded the verified baseline."
                       if route.deviation else "The measured route stayed within the deviation thresholds.")
            return dict(ticket_id=ticket_id, mode="rules", _evidence_version=evidence_version,
                        recommendation="route_deviation" if route.deviation else "route_consistent",
                        explanation=summary, route=route.summary(), evidence=[trip_id, "route_summary"],
                        next_step="Review the route with the rider.", **zones)
        payment = records["payment_status"]
        if "settled" not in payment:
            reason = PAYMENT_REVIEW_REASONS.get(payment.get("review_reason"), "The settlement could not be verified.")
            return needs_review(ticket_id, reason)
        policy = records["policy_search"]
        if not policy.get("policy") or policy["policy"] != records["fare_breakdown"].get("policy"):
            return needs_review(ticket_id, "The applicable policy is missing or ambiguous.")
        fare = calculate(trip_id, records["trip_summary"], route, records["fare_breakdown"], payment)
    except (HTTPException, PermissionError, SQLAlchemyError, ValueError, KeyError):
        message = ("Check the trip link and GPS evidence." if route_only else
                   "Check the trip link, GPS, fare policy and settlement for conflicts.")
        return needs_review(ticket_id, message)
    result = analyse_dispute(ticket_id, fare, trip_id=trip_id, policy=policy["policy"])
    result["retrieval_mode"] = policy["mode"]
    if result["evidence"]:
        result["policy_clauses"] = policy["citations"]
        result["policy_summary"] = policy["citations"][0]
        facts = generation.FareFacts(recommendation=result["recommendation"],
                                     route_deviation=result["route_deviation"])
        # Chat explains verified tool evidence directly. Analysis can still request a guidance note.
        guidance = await generation.generator.fare(facts, deadline) if use_model else generation.Guidance()
        try:
            # Access or evidence may have changed while a model was running.
            with Session(engine) as db:
                account = session_account(db, digest(token))
                current = binding(db, account, "support", "fare_dispute", ticket_id)
                if (current.trip_id, current.evidence_version) != (trip_id, evidence_version):
                    raise PermissionError
                source = fare_source(db, current)
                if not source or source[0] != policy["policy"] or not set(policy["citations"]) <= set(source[1]):
                    raise PermissionError
                result.update(trip_map(db, current.trip_id))
        except (HTTPException, PermissionError, SQLAlchemyError, ValueError, KeyError):
            return needs_review(ticket_id, "Access or evidence changed. Check the case and retry.")
        if use_model:
            await run_in_threadpool(store_traces, engine, model_traces(ticket_id, guidance))
        result.update(guidance.fields())
        if follow_up:
            # Answer from the same verified amounts and citations shown in the workbench.
            result["chat_answer"] = answer_fare_question(follow_up, fare, result)
    else:
        result.update(generation.Guidance().fields())
    if result["recommendation"] in ("refund", "no_refund"):
        # The API uses this privately to recheck evidence before responding.
        result["_evidence_version"] = evidence_version
    return result


def record_gps_review(engine, token, request: fraud.GPSRequest, finding: fraud.GPSFinding | None, *, route_only=False):
    """Recheck the handoff and record a manual-review outcome in the protected audit."""
    reason = "unavailable"
    evidence = []
    route_zones = {}
    if isinstance(finding, fraud.GPSFinding):
        if finding.request == request:
            reason = finding.uncertainty
            evidence = list(finding.evidence)
        else:
            reason = "rejected"

    try:
        with Session(engine) as db, db.begin():
            # Check current assignment and version in the same transaction as the trace.
            db.connection().exec_driver_sql("BEGIN IMMEDIATE")
            actor = session_account(db, digest(token))
            task = "route_complaint" if route_only else "fare_dispute"
            current = binding(db, actor, "support", task, request.ticket_id)
            if (current.trip_id, current.evidence_version) != (request.trip_id, request.evidence_version):
                reason, evidence = "stale", []
            else:
                # Even on a jump, only the broad endpoints are useful to the operator.
                route_zones = trip_map(db, current.trip_id)
            outcome = dict(reliability="uncertain", uncertainty=reason, evidence=evidence)
            db.add(GPSReview(ticket_id=request.ticket_id, actor_id=actor.id,
                             occurred_at=datetime.now(timezone.utc).isoformat(),
                             request=request.model_dump(), finding=outcome, disposition="needs_review"))
    except (HTTPException, PermissionError, SQLAlchemyError):
        return needs_review(request.ticket_id, "The investigation could not be verified. Check access and retry.")

    message = ("A GPS jump makes the measured distance unreliable." if reason == "unexplained_jump"
               else "The GPS jump could not be verified against current evidence.")
    if not route_only:
        message += " A distance-based refund requires manual review."
    result = needs_review(request.ticket_id, message)
    result["gps_review"] = outcome
    result.update(route_zones)
    return result


def needs_review(ticket_id: str, reason: str) -> dict:
    """Leave the amount absent when the available records cannot justify a decision."""
    return {
        "ticket_id": ticket_id, "mode": "rules", "recommendation": "needs_review",
        "explanation": reason, "evidence": [], "next_step": "Review the missing or unreliable evidence",
        **generation.Guidance().fields(),
    }


def analyse_dispute(ticket_id: str, evidence: FareEvidence | None, *, trip_id: str, policy: str) -> dict:
    """Recommend a disposition. This function cannot approve or issue a refund."""
    if not evidence or not evidence.route or evidence.trip_id != trip_id:
        return needs_review(ticket_id, "No verified trip and route are linked to this case.")
    if not policy or evidence.policy != policy:
        return needs_review(ticket_id, "The applicable fare policy could not be verified.")

    route = evidence.route
    if route.issue:
        return needs_review(ticket_id, route.issue)
    excess = max(Decimal(0), route.actual_km - route.expected_km)
    percent = excess * 100 / route.expected_km
    deviation = route.deviation

    settled = evidence.settled
    justified = evidence.correct_fare
    prior = evidence.prior_corrections
    remaining = evidence.remaining_refundable
    # Zero is a valid amount. An unknown correction or balance cannot default to zero.
    for value in (settled, justified, prior, remaining):
        if value is None or not value.is_finite() or value < 0 or value != value.quantize(Decimal("0.01")):
            return needs_review(ticket_id, "Payment or reconstructed fare evidence is missing or invalid.")
    if prior > settled or remaining > settled - prior:
        return needs_review(ticket_id, "The payment balance conflicts with previous corrections.")

    # The quote is only an estimate. Compare the settlement with the verified fare.
    overcharge = max(Decimal(0), settled - justified)
    if overcharge and not deviation:
        return needs_review(ticket_id, "The route does not establish a covered detour.")
    outstanding = max(Decimal(0), overcharge - prior)
    amount = min(remaining, outstanding)
    symbol = CURRENCY_SYMBOLS.get(evidence.currency, evidence.currency + " ")
    explanation = (
        f"The {symbol}{evidence.estimated:.2f} quote was an estimate. "
        f"{symbol}{settled:.2f} settled against {symbol}{justified:.2f} justified gives {symbol}{overcharge:.2f} "
        f"in excess. Prior corrections of {symbol}{prior:.2f} leave {symbol}{outstanding:.2f} outstanding."
    )
    if amount < outstanding:
        explanation += f" Refundable funds limit the recommendation to {symbol}{amount:.2f}."

    return {
        "ticket_id": ticket_id, "mode": "fixture" if evidence.fixture else "rules", "route_deviation": deviation,
        "route": route.summary(), "components": evidence.components,
        # Present the verified values as data so the UI never has to parse prose.
        "fare_comparison": {
            "estimate": f"{evidence.estimated:.2f}", "settled": f"{settled:.2f}",
            "verified": f"{justified:.2f}", "prior_correction": f"{prior:.2f}", "refundable_balance": f"{remaining:.2f}",
        },
        "excess_km": float(excess), "excess_pct": float(percent),
        "recommendation": "refund" if amount else "no_refund",
        "amount": f"{amount:.2f}", "currency": evidence.currency, "explanation": explanation,
        "evidence": [evidence.trip_id, evidence.policy],
        "next_step": "Submit for independent refund approval" if amount else "No further refund due",
    }


def answer_fare_question(follow_up: FareFollowUp, fare: FareEvidence, result: dict) -> str:
    symbol = CURRENCY_SYMBOLS.get(fare.currency, fare.currency + " ")
    if follow_up == "refund":
        if result["recommendation"] == "no_refund":
            return "The verified fare and payment records show no outstanding refund. " + result["explanation"]
        return (f"The verified records support a {symbol}{result['amount']} refund recommendation "
                "after prior corrections and the refundable balance are applied. Independent approval is required.")
    if follow_up == "policy":
        return f"The verified fare policy is {result['evidence'][1]}. {result['policy_summary']}"
    if follow_up == "refund_reason":
        return result["explanation"]

    if fare.settled <= fare.estimated:
        return (f"The settled fare of {symbol}{fare.settled:.2f} did not exceed "
                f"the {symbol}{fare.estimated:.2f} estimate.")
    difference = fare.settled - fare.estimated
    excess = max(Decimal(0), fare.settled - fare.correct_fare)
    route_note = (f" The measured route was {result['excess_km']:g} km longer than the verified baseline."
                  if result["route_deviation"] else "")
    # The estimate difference does not establish an overcharge or its cause.
    return (f"The settled fare of {symbol}{fare.settled:.2f} was {symbol}{difference:.2f} "
            f"higher than the {symbol}{fare.estimated:.2f} estimate.{route_note} The verified route and policy "
            f"give a fare of {symbol}{fare.correct_fare:.2f}, leaving {symbol}{excess:.2f} "
            "in excess before prior corrections.")
