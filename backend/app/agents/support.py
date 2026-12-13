"""Support can recommend a refund only from authorised, consistent reads."""

import asyncio
from datetime import datetime, timezone
from decimal import Decimal
from time import monotonic

from fastapi import HTTPException
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from . import fraud
from ..models import GPSReview
from ..security.access import digest, session_account
from ..services import generation
from ..services.fares import FareEvidence, calculate
from ..services.routes import Route
from ..services.search import fare_source
from ..tools.mcp_server import binding, connect


async def investigate(engine, token, case_id):
    """Each MCP call rechecks the same assignment and evidence version."""
    deadline = monotonic() + 30
    # This cache belongs to one analysis. Never share it across requests.
    routes = {}
    try:
        async with connect(engine, token, agent="support", task="fare_dispute",
                           case_id=case_id, routes=routes) as (client, args):
            records = {}
            handoff = None
            for name in ("route_summary", "trip_summary", "fare_breakdown", "payment_status", "policy_search"):
                inputs = args if name != "policy_search" else {
                    "case_id": case_id, "evidence_version": args["evidence_version"]}
                result = await client.call_tool(name, inputs)
                if result.isError or not result.structuredContent:
                    return needs_review(case_id, "Evidence unavailable. Check access and retry.")
                records[name] = result.structuredContent
                # Stop before reading payments or policy when distance cannot be trusted.
                if name == "route_summary" and result.structuredContent.get("gps_jump") is True:
                    handoff = fraud.GPSRequest(**args)
                    break
        # Close Support's tool session before opening the narrower Fraud session.
        if handoff:
            return await review_jump(engine, token, handoff, routes)
        route = Route.from_summary(records["route_summary"])
        if route.issue:
            return needs_review(case_id, route.issue)
        if "settled" not in records["payment_status"]:
            return needs_review(case_id, "Check for pending, duplicate or conflicting payment records.")
        policy = records["policy_search"]
        if not policy.get("policy") or policy["policy"] != records["fare_breakdown"].get("policy"):
            return needs_review(case_id, "The applicable policy is missing or ambiguous.")
        fare = calculate(args["trip_id"], records["trip_summary"], route,
                         records["fare_breakdown"], records["payment_status"])
    except (PermissionError, ValueError, KeyError):
        return needs_review(case_id, "Check the trip link, GPS, fare policy and settlement for conflicts.")
    result = analyse_dispute(case_id, fare, trip_id=args["trip_id"], policy=policy["policy"])
    result["retrieval_mode"] = policy["mode"]
    if result["evidence"]:
        result["policy_clauses"] = policy["citations"]
        result["policy_summary"] = policy["citations"][0]
        facts = generation.FareFacts(recommendation=result["recommendation"],
                                     route_deviation=result["route_deviation"])
        guidance = await generation.generator.fare(facts, deadline)
        try:
            # Access or evidence may have changed while a model was running.
            with Session(engine) as db:
                account = session_account(db, digest(token))
                current = binding(db, account, "support", "fare_dispute", case_id)
                if (current.trip_id, current.evidence_version) != (args["trip_id"], args["evidence_version"]):
                    raise PermissionError
                source = fare_source(db, current)
                if not source or source[0] != policy["policy"] or not set(policy["citations"]) <= set(source[1]):
                    raise PermissionError
        except (HTTPException, PermissionError, SQLAlchemyError, ValueError, KeyError):
            return needs_review(case_id, "Access or evidence changed. Check the case and retry.")
        result.update(guidance.fields())
    else:
        result.update(generation.Guidance().fields())
    return result


async def review_jump(engine, token, request: fraud.GPSRequest, routes):
    """A failed or stale handoff must never fall through to a refund."""
    try:
        async with asyncio.timeout(5):
            tools = connect(engine, token, agent="fraud", task="gps_investigation",
                            case_id=request.case_id, routes=routes)
            finding = await fraud.investigate(tools, request)
    except Exception:
        # Do not expose transport errors, tokens or rejected evidence to the operator.
        finding = None

    reason = "unavailable"
    evidence = []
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
            current = binding(db, actor, "support", "fare_dispute", request.case_id)
            if (current.trip_id, current.evidence_version) != (request.trip_id, request.evidence_version):
                reason, evidence = "stale", []
            outcome = dict(reliability="uncertain", uncertainty=reason, evidence=evidence)
            db.add(GPSReview(case_id=request.case_id, actor_id=actor.id,
                             occurred_at=datetime.now(timezone.utc).isoformat(),
                             request=request.model_dump(), finding=outcome, disposition="needs_review"))
    except (HTTPException, PermissionError, SQLAlchemyError):
        return needs_review(request.case_id, "The investigation could not be verified. Check access and retry.")

    message = ("A GPS jump makes the measured distance unreliable." if reason == "unexplained_jump"
               else "The GPS jump could not be verified against current evidence.")
    result = needs_review(request.case_id, message + " A distance-based refund requires manual review.")
    result["gps_review"] = outcome
    return result


def needs_review(case_id: str, reason: str) -> dict:
    """Leave the amount absent when the available records cannot justify a decision."""
    return {
        "case_id": case_id, "mode": "rules", "recommendation": "needs_review",
        "explanation": reason, "evidence": [], "next_step": "Review the missing or unreliable evidence",
        **generation.Guidance().fields(),
    }


def analyse_dispute(case_id: str, evidence: FareEvidence | None, *, trip_id: str, policy: str) -> dict:
    """Recommend a disposition. This function cannot approve or issue a refund."""
    if not evidence or not evidence.route or evidence.trip_id != trip_id:
        return needs_review(case_id, "No verified trip and route are linked to this case.")
    if not policy or evidence.policy != policy:
        return needs_review(case_id, "The applicable fare policy could not be verified.")

    route = evidence.route
    if route.issue:
        return needs_review(case_id, route.issue)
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
            return needs_review(case_id, "Payment or reconstructed fare evidence is missing or invalid.")
    if prior > settled or remaining > settled - prior:
        return needs_review(case_id, "The payment balance conflicts with previous corrections.")

    # The quote is only an estimate. Compare the settlement with the verified fare.
    overcharge = max(Decimal(0), settled - justified)
    if overcharge and not deviation:
        return needs_review(case_id, "The route does not establish a covered detour.")
    outstanding = max(Decimal(0), overcharge - prior)
    amount = min(remaining, outstanding)
    symbol = {"INR": "₹", "USD": "US$"}.get(evidence.currency, evidence.currency + " ")
    explanation = (
        f"The {symbol}{evidence.estimated:.2f} quote was an estimate. "
        f"{symbol}{settled:.2f} settled against {symbol}{justified:.2f} justified gives {symbol}{overcharge:.2f} "
        f"in excess. Prior corrections of {symbol}{prior:.2f} leave {symbol}{outstanding:.2f} outstanding."
    )
    if amount < outstanding:
        explanation += f" Refundable funds limit the recommendation to {symbol}{amount:.2f}."

    return {
        "case_id": case_id, "mode": "fixture" if evidence.fixture else "rules", "route_deviation": deviation,
        "route": route.summary(), "components": evidence.components,
        "excess_km": float(excess), "excess_pct": float(percent),
        "recommendation": "refund" if amount else "no_refund",
        "amount": f"{amount:.2f}", "currency": evidence.currency, "explanation": explanation,
        "evidence": [evidence.trip_id, evidence.policy],
        "next_step": "Submit for independent refund approval" if amount else "No further refund due",
    }
