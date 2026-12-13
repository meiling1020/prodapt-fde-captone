"""Screen committed reports and offer a separate read-only Safety review."""

import asyncio
import hashlib
import json
import logging
import re
from datetime import datetime, timezone
from time import monotonic

from fastapi import HTTPException
from sqlalchemy import or_, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from ..models import Account, AuditEvent, Case, ReportOriginal, Role, SafetyAdvisory, SafetyQueueItem
from ..security.access import permissions
from ..services import generation
from ..services.triage import enqueue

LOG = logging.getLogger(__name__)
REVIEW_TOOLS = ("classify_safety_report", "get_safety_policy", "get_safety_case_status")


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


def snapshot(db, case_id):
    case = db.get(Case, case_id)
    original = db.get(ReportOriginal, case_id)
    queue = db.get(SafetyQueueItem, case_id)
    if (not case or not original or case.access_label not in ("support", "safety")
            or (queue and queue.severity == "S1")):
        return None
    # Keep the digest local. Changes in evidence, owner or queue state invalidate a reply.
    values = [case.assigned_to, case.access_label, case.category, original.description,
              original.indicators, original.submitted_type, original.trip_id, original.rider_alias,
              original.reported_at, original.needs_trip_follow_up]
    if queue:
        values.extend([queue.severity, queue.reason, queue.queue_received_at, queue.validated_at,
                       queue.queue_deadline, queue.human_acknowledged_at, queue.follow_up_case_id])
    return hashlib.sha256(json.dumps(values, sort_keys=True).encode()).hexdigest(), case, original, queue


def load_pending(engine, case_id):
    with Session(engine) as db:
        marker = db.get(SafetyAdvisory, case_id)
        current = snapshot(db, case_id)
        if not marker or marker.status != "pending" or not current:
            return None
        try:
            facts = facts_for(current[2])
        except (TypeError, ValueError):
            facts = None
        return current[0], facts


def store_result(engine, case_id, version, result):
    with Session(engine) as db, db.begin():
        db.connection().exec_driver_sql("BEGIN IMMEDIATE")
        marker = db.get(SafetyAdvisory, case_id)
        if not marker or marker.status != "pending":
            return
        current = snapshot(db, case_id)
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
                AuditEvent.case_id == case_id, AuditEvent.event == "report_received"
            ).order_by(AuditEvent.id).limit(1))
            if not first_seen:
                marker.status = "discarded"
                return
            reviewer = db.get(Account, "ADM-01")
            assigned = reviewer and reviewer.role == Role.ADMIN and "safety_team" in permissions(reviewer)
            case.access_label, case.category = "safety", "safety"
            case.assigned_to = reviewer.id if assigned else None
            enqueue(db, case_id, "advisory_review", datetime.fromisoformat(first_seen))
            if not assigned:
                db.add(AuditEvent(case_id=case_id, event="safety_assignment_pending",
                                  occurred_at=now.isoformat()))
        db.add(AuditEvent(case_id=case_id, event="safety_advisory_flagged", occurred_at=now.isoformat()))


async def screen_case(engine, case_id):
    pending = await run_in_threadpool(load_pending, engine, case_id)
    if pending is None:
        return
    version, facts = pending
    result = (await generation.generator.safety(facts, monotonic() + 4)
              if facts is not None else generation.Guidance())
    await run_in_threadpool(store_result, engine, case_id, version, result)


def pending_ids(engine):
    with Session(engine) as db:
        return list(db.scalars(select(SafetyAdvisory.case_id)
            .outerjoin(SafetyQueueItem, SafetyQueueItem.case_id == SafetyAdvisory.case_id)
            .where(SafetyAdvisory.status == "pending",
                   or_(SafetyQueueItem.severity.is_(None), SafetyQueueItem.severity != "S1"))
            .order_by(SafetyAdvisory.case_id).limit(8)))


async def worker(engine):
    """One local worker resumes pending checks after restart, outside intake."""
    while True:
        await asyncio.sleep(0.5)
        try:
            for case_id in await run_in_threadpool(pending_ids, engine):
                await screen_case(engine, case_id)
        except SQLAlchemyError:
            LOG.warning("Safety advisory worker could not access storage. Pending checks can retry.")


async def review(engine, token, case_id):
    # Optional MCP guidance is requested separately from queue delivery.
    from ..tools.mcp_server import connect

    try:
        async with connect(engine, token, agent="safety", task="safety_review", case_id=case_id) as (tools, args):
            guidance = {}
            for name in REVIEW_TOOLS:
                result = await tools.call_tool(name, args)
                if result.isError or not result.structuredContent:
                    raise PermissionError
                guidance[name] = result.structuredContent
            return guidance
    except (PermissionError, HTTPException, SQLAlchemyError):
        raise HTTPException(404, "Safety guidance unavailable") from None
    except Exception:
        # The separate queue remains readable during an MCP outage.
        raise HTTPException(503, "Safety guidance unavailable") from None
