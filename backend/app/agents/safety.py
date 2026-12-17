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
from sqlalchemy import or_, select
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool
from typing_extensions import NotRequired, TypedDict

from .monitoring import monitor, monitored_node
from ..models import AuditEvent, Ticket, ReportOriginal, SafetyAdvisory, SafetyQueueItem
from ..security.access import digest, session_account
from ..services import chat_intent, generation
from ..services.audit import model_traces, store_traces
from ..services.tickets.safety_assignment import safety_reviewer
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
            reviewer = safety_reviewer(db)
            case.access_label, case.category = "safety", "safety"
            case.assigned_to = reviewer.id if reviewer else None
            enqueue(db, ticket_id, "advisory_review", datetime.fromisoformat(first_seen))
            if not reviewer:
                db.add(AuditEvent(ticket_id=ticket_id, event="safety_assignment_pending",
                                  occurred_at=now.isoformat()))
        db.add(AuditEvent(ticket_id=ticket_id, event="safety_advisory_flagged", occurred_at=now.isoformat()))


async def screen_case(engine, ticket_id):
    pending = await run_in_threadpool(load_pending, engine, ticket_id)
    if pending is None:
        return
    version, facts = pending
    with monitor("safety.screen"):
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


async def worker(engine):
    """One local worker resumes pending checks after restart, outside intake."""
    while True:
        await asyncio.sleep(0.5)
        try:
            for ticket_id in await run_in_threadpool(pending_ids, engine):
                await screen_case(engine, ticket_id)
        except SQLAlchemyError:
            LOG.warning("Safety advisory worker could not access storage. Pending checks can retry.")


class SafetyState(TypedDict):
    topic: NotRequired[str | None]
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


@monitored_node
async def screen_signals(state: SafetyState) -> dict:
    facts = state["facts"]
    guidance = (await generation.generator.safety(facts, monotonic() + 4)
                if facts is not None else generation.Guidance())
    return {"advisory": guidance}


@monitored_node
async def read_review_guidance(state: SafetyState, runtime: Runtime[ReviewContext]) -> dict:
    from ..tools.mcp_server import connect

    context = runtime.context
    async with connect(context.engine, context.token, agent="safety", task="safety_review",
                       ticket_id=state["ticket_id"]) as (tools, args):
        guidance = {}
        selected = {
            "severity": ("get_safety_case_status",),
            "severity_reason": ("get_safety_case_status", "classify_safety_report"),
            "steps": ("get_safety_policy",),
            "acknowledgement": ("get_safety_case_status",),
        }
        for name in selected.get(state.get("topic"), REVIEW_TOOLS):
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


async def review(engine, token, ticket_id, topic=None):
    # This optional read runs separately from deterministic queue delivery.
    try:
        with monitor("safety.review"):
            result = await workflow.ainvoke({"ticket_id": ticket_id, "topic": topic}, context=ReviewContext(engine, token))
        return result["guidance"]
    except (PermissionError, HTTPException, SQLAlchemyError):
        raise HTTPException(404, "Safety guidance unavailable") from None
    except Exception:
        # The separate queue remains readable during an MCP outage.
        raise HTTPException(503, "Safety guidance unavailable") from None


REASONS = {
    "immediate_danger": "The report indicates immediate danger.",
    "danger_in_text": "The safety rules detected signs of current danger in the report.",
    "ongoing_injury": "An injury was reported during an ongoing trip.",
    "serious_past_incident": "A serious incident was reported and the rider indicated they are now safe.",
    "past_concerning_driving": "The completed trip was flagged for concerning driving.",
    "safety_follow_up": "This is a follow-up to a prior safety report.",
    "safety_follow_up_unlinked": "This appears to be a follow-up without a verified prior link.",
}


def check_assignment(engine, token, ticket_id):
    from ..tools.mcp_server import binding

    with Session(engine) as db:
        try:
            binding(db, session_account(db, digest(token)), "safety", "safety_review", ticket_id)
        except PermissionError:
            raise HTTPException(404, "Safety guidance unavailable") from None


async def answer_question(engine, token, ticket_id, question, previous=None, include_topic=False, *, selected=None):
    phrase = chat_intent.normalize(question)
    await run_in_threadpool(check_assignment, engine, token, ticket_id)
    if chat_intent.denial(phrase):
        raise HTTPException(422, "Unsupported safety question")
    topic = selected or REVIEW_QUESTIONS.get(phrase)
    if not topic:
        topic = await chat_intent.resolve(phrase, "safety", previous, engine, ticket_id)
    if not topic:
        return {"answer": chat_intent.QUESTIONS["safety"], "clarify": True}
    guidance = await review(engine, token, ticket_id, topic)
    extra = {"chat_topic": topic} if include_topic else {}
    if topic == "steps":
        policy = guidance["get_safety_policy"]
        return {**extra, "answer": f"Follow {policy['policy']}.", "steps": policy["next_15_minutes"]}
    status = guidance["get_safety_case_status"]
    if topic == "acknowledgement":
        answer = ("A human reviewer has acknowledged this report." if status["human_acknowledged_at"]
                  else "The report is in the queue and is awaiting human acknowledgement.")
        return {**extra, "answer": answer}
    severity = status["severity"]
    if severity is None:
        return {"answer": "This report is awaiting severity classification."}
    answer = f"Recorded severity: {severity}."
    if topic == "severity_reason":
        classification = guidance["classify_safety_report"]
        reason = REASONS.get(classification["reason"])
        if status.get("human_classified"):
            reason = "The assigned Safety Admin set this severity after review."
        elif classification["severity"] != severity or not reason:
            reason = "The current checks cannot confirm the recorded reason. Request human review."
        answer += " " + reason
    return {**extra, "answer": answer}
