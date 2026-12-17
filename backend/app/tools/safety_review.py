"""Protected read-only Safety review projections for MCP."""

import hashlib
import json
from datetime import datetime

from sqlalchemy import select

from ..ticket_ids import legacy_ticket_id
from ..models import Ticket, ReportOriginal, SafetyQueueItem, SafetySeverityChange
from ..services.tickets.intake import SafetyIndicators
from ..services.tickets.triage import POLICY, REASON_SEVERITY, assess_signals, deadline_for, policy_steps


def evidence_version(item, original):
    # The digest binds the current report and queue state without exposing either.
    values = [original.description, original.indicators, original.submitted_type,
              original.needs_trip_follow_up, item.severity, item.reason,
              legacy_ticket_id(item.follow_up_ticket_id) if item.follow_up_ticket_id else None,
              item.validated_at, item.queue_deadline, item.queue_received_at, item.human_acknowledged_at]
    return hashlib.sha256(json.dumps(values, sort_keys=True).encode()).hexdigest()


def projection(db, ticket_id, tool):
    case = db.get(Ticket, ticket_id)
    item, original = db.get(SafetyQueueItem, ticket_id), db.get(ReportOriginal, ticket_id)
    if not item or not original:
        raise PermissionError
    if tool == "classify_safety_report":
        indicators = SafetyIndicators.model_validate({
            key: value for key, value in original.indicators.items() if key in SafetyIndicators.model_fields
        })
        supplied_reference = bool(item.follow_up_ticket_id or original.indicators.get("follow_up_case_id")
                                  or original.indicators.get("follow_up_ticket_id"))
        reason = assess_signals(original.submitted_type, original.description, indicators, supplied_reference)
        if reason == "safety_follow_up" and not item.follow_up_ticket_id:
            reason = "needs_review"
        deadline = deadline_for(datetime.fromisoformat(item.validated_at), REASON_SEVERITY.get(reason))
        return {"severity": REASON_SEVERITY.get(reason), "reason": reason or "needs_review",
                "queue_deadline": deadline.isoformat() if deadline else None}
    if tool == "get_safety_policy":
        return {"policy": POLICY, "version": "v1",
                "next_15_minutes": policy_steps(item.severity, original.needs_trip_follow_up, bool(case.assigned_to),
                                                prior_link_verified=bool(item.follow_up_ticket_id))}
    if tool == "get_safety_case_status":
        reviewed = db.scalar(select(SafetySeverityChange.id).where(
            SafetySeverityChange.ticket_id == ticket_id).limit(1))
        return {**({"human_classified": True} if reviewed else {}),
                "severity": item.severity, "queue_received_at": item.queue_received_at,
                "queue_deadline": item.queue_deadline, "human_acknowledged_at": item.human_acknowledged_at}
    raise PermissionError
