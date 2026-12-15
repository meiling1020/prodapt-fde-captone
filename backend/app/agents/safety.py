"""Screen committed reports and offer a separate read-only Safety review."""

import asyncio
import hashlib
import json
import logging
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from time import monotonic

from fastapi import HTTPException
from langgraph.graph import END, START, StateGraph
from langgraph.runtime import Runtime
from langsmith import tracing_context
from sqlalchemy import or_, select
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool
from typing_extensions import NotRequired, TypedDict

from ..models import Account, AuditEvent, Ticket, ReportOriginal, Role, SafetyAdvisory, SafetyQueueItem
from ..security.access import permissions
from ..services import generation
from ..services.audit import model_traces, store_traces
from ..services.tickets.triage import enqueue

LOG = logging.getLogger(__name__)
REVIEW_TOOLS = ("classify_safety_report", "get_safety_policy", "get_safety_case_status")
REVIEW_QUESTIONS = {
    "how urgent is this report": "severity",
    "how urgent is this": "severity",
    "is this urgent": "severity",
    "what is the severity": "severity",
    "what is the severity of this report": "severity",
    "what's the severity": "severity",
    "what severity is this": "severity",
    "what should i do next": "steps",
    "what should we do next": "steps",
    "what are the next steps": "steps",
    "what happens next": "steps",
    "what should happen in the next 15 minutes": "steps",
    "has this been acknowledged": "acknowledgement",
    "has anyone acknowledged this report": "acknowledgement",
    "has the report been acknowledged": "acknowledgement",
    "what is the status": "acknowledgement",
    "what is the status of this report": "acknowledgement",
    "what's the status of this report": "acknowledgement",
}


def facts_for(original: ReportOriginal) -> generation.SafetyFacts:
    # Reduce untrusted text to fixed signals. Never send a sentence to a provider.
    words = original.description.casefold()
    return generation.SafetyFacts(
        category="safety" if original.submitted_type == "safety" else "ordinary",
        access_obstacle=bool(re.search(r"\b(?:door|handle|child lock|unlock)\b", words)),
        movement_control=bool(re.search(r"\b(?:pulled away|would not stop|took control|would not open)\b", words)),
        explicit_risk_word=bool(re.search(r"\b(?:unsafe|danger|trapped|injur\w*|assault\w*)\b", words)),
        ongoing=original.indicators.get("ongoing"),
        injury=original.indicators.get("injury"),
    )


def snapshot(db, ticket_id):
    case = db.get(Ticket, ticket_id)
    original = db.get(ReportOriginal, ticket_id)
    queue = db.get(SafetyQueueItem, ticket_id)
    if (not case or case.deleted_at or not original or case.access_label not in ("support", "safety")
            or (queue and queue.severity == "S1")):
        return None
    # Keep the digest local. Changes in evidence, owner or queue state invalidate a reply.
    values = [case.assigned_to, case.access_label, case.category, original.description,
              original.indicators, original.submitted_type, original.trip_id, original.rider_alias,
              original.reported_at, original.needs_trip_follow_up]
    if queue:
        values.extend([queue.severity, queue.reason, queue.queue_received_at, queue.validated_at,
                       queue.queue_deadline, queue.human_acknowledged_at, queue.follow_up_ticket_id])
    return hashlib.sha256(json.dumps(values, sort_keys=True).encode()).hexdigest(), case, original, queue


def load_pending(engine, ticket_id):
    with Session(engine) as db:
        marker = db.get(SafetyAdvisory, ticket_id)
        current = snapshot(db, ticket_id)
        if not marker or marker.status != "pending" or not current:
            return None
        try:
            facts = facts_for(current[2])
        except (TypeError, ValueError):
            facts = None
        return current[0], facts


def store_result(engine, ticket_id, version, result):
    with Session(engine) as db, db.begin():
        db.connection().exec_driver_sql("BEGIN IMMEDIATE")
        marker = db.get(SafetyAdvisory, ticket_id)
        if not marker or marker.status != "pending":
            return
        current = snapshot(db, ticket_id)
        now = datetime.now(timezone.utc)
        marker.evidence_version, marker.screened_at = version, now.isoformat()
        if not current or current[0] != version:
            marker.status = "discarded"
            return

        # A provider can only suggest review. The backend owns any access change.
        mode = result.mode
        marker.mode = mode if mode in ("openai", "local_slm") else "rules_only"
        if marker.mode == "rules_only" or result.note not in ("review", "clear"):
            marker.status = "unavailable"
            return
        marker.status = "flagged" if result.note == "review" else "clear"
        if marker.status == "clear":
            return
        _, case, _, queue = current
        if case.access_label == "support" and not queue:
            first_seen = db.scalar(select(AuditEvent.occurred_at).where(
                AuditEvent.ticket_id == ticket_id, AuditEvent.event == "report_received"
            ).order_by(AuditEvent.id).limit(1))
            if not first_seen:
                marker.status = "discarded"
                return
            reviewer = db.get(Account, "ADM-01")
            assigned = reviewer and reviewer.role == Role.ADMIN and "safety_team" in permissions(reviewer)
            case.access_label, case.category = "safety", "safety"
            case.assigned_to = reviewer.id if assigned else None
            enqueue(db, ticket_id, "advisory_review", datetime.fromisoformat(first_seen))
            if not assigned:
                db.add(AuditEvent(ticket_id=ticket_id, event="safety_assignment_pending",
                                  occurred_at=now.isoformat()))
        db.add(AuditEvent(ticket_id=ticket_id, event="safety_advisory_flagged", occurred_at=now.isoformat()))


async def screen_case(engine, ticket_id):
    pending = await run_in_threadpool(load_pending, engine, ticket_id)
    if pending is None:
        return
    version, facts = pending
    with tracing_context(enabled=False):
        screened = await workflow.ainvoke({"ticket_id": ticket_id, "facts": facts})
    result = screened["advisory"]
    await run_in_threadpool(store_result, engine, ticket_id, version, result)
    await run_in_threadpool(store_traces, engine, model_traces(ticket_id, result))


def pending_ids(engine):
    with Session(engine) as db:
        return list(db.scalars(select(SafetyAdvisory.ticket_id)
            .join(Ticket, Ticket.id == SafetyAdvisory.ticket_id)
            .outerjoin(SafetyQueueItem, SafetyQueueItem.ticket_id == SafetyAdvisory.ticket_id)
            .where(Ticket.deleted_at.is_(None), SafetyAdvisory.status == "pending",
                   or_(SafetyQueueItem.severity.is_(None), SafetyQueueItem.severity != "S1"))
            .order_by(SafetyAdvisory.ticket_id).limit(8)))


async def worker(engine, stop: asyncio.Event):
    """Resume committed advisory checks until the API requests shutdown."""
    while not stop.is_set():
        try:
            await asyncio.wait_for(stop.wait(), timeout=0.5)
            return
        except TimeoutError:
            pass
        try:
            for ticket_id in await run_in_threadpool(pending_ids, engine):
                if stop.is_set():
                    return
                await screen_case(engine, ticket_id)
        except SQLAlchemyError:
            LOG.warning("Safety advisory worker could not access storage. Pending checks can retry.")


class SafetyState(TypedDict):
    ticket_id: str
    facts: NotRequired[generation.SafetyFacts | None]
    advisory: NotRequired[generation.Guidance]
    guidance: NotRequired[dict[str, dict]]


@dataclass
class ReviewContext:
    engine: Engine = field(repr=False)
    token: str = field(repr=False)


def choose_safety_task(state: SafetyState) -> str:
    # The application chooses a path after intake has committed the report.
    return "screen_signals" if "facts" in state else "read_review_guidance"


async def screen_signals(state: SafetyState) -> dict:
    facts = state["facts"]
    guidance = (await generation.generator.safety(facts, monotonic() + 4)
                if facts is not None else generation.Guidance())
    return {"advisory": guidance}


async def read_review_guidance(state: SafetyState, runtime: Runtime[ReviewContext]) -> dict:
    from ..tools.mcp_server import connect

    context = runtime.context
    async with connect(context.engine, context.token, agent="safety", task="safety_review",
                       ticket_id=state["ticket_id"]) as (tools, args):
        guidance = {}
        for name in REVIEW_TOOLS:
            result = await tools.call_tool(name, args)
            if result.isError or not result.structuredContent:
                raise PermissionError
            guidance[name] = result.structuredContent
        return {"guidance": guidance}


builder = StateGraph(SafetyState, context_schema=ReviewContext)
builder.add_node(screen_signals)
builder.add_node(read_review_guidance)
builder.add_conditional_edges(START, choose_safety_task, ["screen_signals", "read_review_guidance"])
builder.add_edge("screen_signals", END)
builder.add_edge("read_review_guidance", END)
workflow = builder.compile()


async def review(engine, token, ticket_id):
    # This optional read runs separately from deterministic queue delivery.
    try:
        with tracing_context(enabled=False):
            result = await workflow.ainvoke({"ticket_id": ticket_id}, context=ReviewContext(engine, token))
        return result["guidance"]
    except (PermissionError, HTTPException, SQLAlchemyError):
        raise HTTPException(404, "Safety guidance unavailable") from None
    except Exception:
        # The separate queue remains readable during an MCP outage.
        raise HTTPException(503, "Safety guidance unavailable") from None


async def answer_question(engine, token, ticket_id, question):
    # Match complete questions so extra instructions or private requests cannot reach tools.
    phrase = " ".join(question.casefold().replace("’", "'").split()).rstrip("?!. ")
    phrase = phrase.removeprefix("please, ").removeprefix("please ").removesuffix(" please").rstrip(", ")
    topic = REVIEW_QUESTIONS.get(phrase)
    if topic is None:
        raise HTTPException(422, "Unsupported safety question")
    guidance = await review(engine, token, ticket_id)
    status = guidance["get_safety_case_status"]
    if topic == "steps":
        policy = guidance["get_safety_policy"]
        return {"answer": f"Follow {policy['policy']}.", "steps": policy["next_15_minutes"]}
    if topic == "acknowledgement":
        answer = ("A human reviewer has acknowledged this report." if status["human_acknowledged_at"]
                  else "The report is in the queue and is awaiting human acknowledgement.")
        return {"answer": answer}
    severity = status["severity"]
    if severity is None:
        return {"answer": "This report is awaiting severity classification."}
    return {"answer": f"Recorded severity: {severity}."}
