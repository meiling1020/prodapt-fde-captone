"""Local demo rules run synchronously, with no model, search or MCP calls."""

import re
from datetime import datetime, timedelta, timezone
from typing import TYPE_CHECKING

from sqlalchemy.orm import Session

from ...models import AuditEvent, SafetyQueueItem

if TYPE_CHECKING:
    from .intake import RiderReport


# The queue records routing deadlines. Human review targets are separate.
ROUTING_SECONDS = {"S1": 60, "S2": 300, "S3": 900, "S4": 900}
REVIEW_SECONDS = {"S2": 900, "S3": 14400, "S4": 86400}
REASON_SEVERITY = {
    "immediate_danger": "S1", "danger_in_text": "S1", "ongoing_injury": "S1",
    "serious_past_incident": "S2", "past_concerning_driving": "S3", "safety_follow_up": "S4",
}
POLICY = "DEMO-SAFETY-v1 §1"


def assess(report: "RiderReport") -> str | None:
    """Return a safe reason code, keeping the original text out of the queue."""
    return assess_signals(report.type, report.description, report.safety_indicators, bool(report.follow_up_ticket_id))


def assess_signals(category, description, signals, follow_up=False):
    text = " ".join(description.lower().replace("’", "'").split())
    # A conflicting checkbox or fare category cannot cancel a clear danger signal.
    if signals.immediate_danger:
        return "immediate_danger"
    # A past incident can still need review. Remove only the resolved phrase
    # so a separate current threat in the same report still triggers S1.
    current = text
    safe_now = signals.ongoing is not True and bool(re.search(r"\b(?:(?:i am|i'm|im) safe now|got home safely|reached safety)\b", text))
    if safe_now:
        current = re.sub(r"\bwas (?:trapped|locked in|in danger)\b", "", text)
    if re.search(
        r"\b(?:(?:cannot|can't|can not|unable to) (?:get out|exit|leave)|"
        r"(?:won't|will not|refusing to|refuses to) let me (?:out|leave|exit)|"
        r"refuses to stop and i am still inside|trapped|locked in|"
        r"(?:in |immediate )danger|in immediate danger|being attacked|attacking me now|"
        r"(?:unsafe|not safe) right now)\b", current
    ):
        return "danger_in_text"
    if signals.ongoing and signals.injury:
        return "ongoing_injury"

    # Require an explicit past-tense cue before assigning a less urgent severity.
    if safe_now and re.search(
        r"\b(?:was trapped|was locked in|was in danger|was assaulted|driver hit me|"
        r"after an assault|threatened me|there was an attack)\b", text
    ):
        return "serious_past_incident"
    finished = signals.ongoing is not True and (signals.ongoing is False or re.search(
        r"\b(?:(?:trip|ride) (?:ended|is over|was over)|completed (?:trip|ride))\b", text))
    if finished and re.search(r"\b(?:drove recklessly|erratic driving|speeding|unsafe turns)\b", text) and not signals.injury:
        return "past_concerning_driving"

    risky = re.search(
        r"\b(?:unsafe|safety|danger|injur\w*|hurt|accident|crash\w*|assault\w*|"
        r"trapped|locked in|asked (?:him|her|them|the driver) to stop|keeps driving|"
        r"harass\w*|threat\w*|scared|not safe|reckless\w*|erratic|speeding)\b", text
    )
    # A reference only makes this a candidate. Intake checks ownership before linking.
    if follow_up and not signals.ongoing and not signals.injury:
        if re.fullmatch(r"(?:please )?(?:(?:share an update|checking for an update|following up|follow-up)"
                        r"(?: on my (?:safety )?(?:case|report))?|update my earlier safety report)"
                        r"[.!?]?(?: no new issues[.!?]?)?", text):
            return "safety_follow_up"
    if category == "safety" or follow_up or risky or any(signals.model_dump().values()):
        return "needs_review"
    return None


def enqueue(db: Session, ticket_id: str, reason: str, validated_at: datetime,
            *, follow_up_ticket_id: str | None = None) -> datetime | None:
    """Stage the entry and audit in the intake transaction. Return a new S1 deadline."""
    # Intake already holds the SQLite write lock. Replays keep the first timestamps.
    if db.get(SafetyQueueItem, ticket_id) is not None:
        return None

    severity = REASON_SEVERITY.get(reason)
    deadline = deadline_for(validated_at, severity)
    received = datetime.now(timezone.utc).isoformat()
    db.add(SafetyQueueItem(
        ticket_id=ticket_id, severity=severity, reason=reason, follow_up_ticket_id=follow_up_ticket_id,
        validated_at=validated_at.isoformat(), queue_received_at=received,
        queue_deadline=deadline.isoformat() if deadline else None,
    ))
    db.add(AuditEvent(ticket_id=ticket_id, event="s1_queued" if severity == "S1" else "safety_review_queued",
                      occurred_at=received))
    return deadline if severity == "S1" else None


def deadline_for(start, severity, *, review=False):
    seconds = (REVIEW_SECONDS if review else ROUTING_SECONDS).get(severity)
    return start + timedelta(seconds=seconds) if seconds else None


def policy_steps(severity, missing_trip, assigned):
    steps = {
        "S1": "Start urgent safety review immediately.",
        "S2": "Confirm the rider is safe and prioritise human review.",
        "S3": "Review the reported driving concern and clarify missing facts.",
        "S4": "Check the linked case for changes and assign follow-up.",
    }
    actions = [steps.get(severity, "Review promptly to determine severity."),
               "Record human acknowledgement separately."]
    if not assigned:
        actions.append("Assignment pending. Alert the safety lead.")
    if missing_trip:
        actions.append("Follow up on the missing trip reference without delaying review.")
    return actions
