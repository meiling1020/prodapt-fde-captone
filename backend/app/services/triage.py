"""Local demo rules run synchronously, with no model, search or MCP calls."""

import re
from datetime import datetime, timedelta, timezone
from typing import TYPE_CHECKING

from sqlalchemy.orm import Session

from ..models import AuditEvent, SafetyQueueItem

if TYPE_CHECKING:
    from .intake import RiderReport


def assess(report: "RiderReport") -> str | None:
    """Return a safe reason code, keeping the original text out of the queue."""
    signals = report.safety_indicators
    text = " ".join(report.description.lower().replace("’", "'").split())
    # A conflicting checkbox or fare category cannot cancel a clear danger signal.
    if signals.immediate_danger:
        return "immediate_danger"
    # A past incident can still need review. Remove only the resolved phrase
    # so a separate current threat in the same report still triggers S1.
    current = text
    if re.search(r"\b(?:i am|i'm|im) safe now\b", text):
        current = re.sub(r"\bwas (?:trapped|locked in|in danger)\b", "", text)
    if re.search(
        r"\b(?:(?:cannot|can't|can not|unable to) (?:get out|exit|leave)|"
        r"(?:won't|will not|refusing to|refuses to) let me (?:out|leave|exit)|"
        r"refuses to stop and i am still inside|trapped|locked in|"
        r"(?:in |immediate )danger|in immediate danger|being attacked|"
        r"(?:unsafe|not safe) right now)\b", current
    ):
        return "danger_in_text"
    if signals.ongoing and signals.injury:
        return "ongoing_injury"

    # Uncertain safety reports stay restricted until a person can assess them.
    if report.type == "safety" or any(signals.model_dump().values()) or re.search(
        r"\b(?:unsafe|safety|danger|injur\w*|hurt|accident|crash\w*|assault\w*|"
        r"trapped|locked in|asked (?:him|her|them|the driver) to stop|keeps driving|"
        r"harass\w*|threat\w*|scared|not safe)\b", text
    ):
        return "needs_review"
    return None


def enqueue(db: Session, case_id: str, reason: str, validated_at: datetime) -> datetime | None:
    """Stage the entry and audit in the intake transaction. Return a new S1 deadline."""
    # Intake already holds the SQLite write lock. Replays keep the first timestamps.
    if db.get(SafetyQueueItem, case_id) is not None:
        return None

    urgent = reason != "needs_review"
    deadline = validated_at + timedelta(seconds=60) if urgent else None
    received = datetime.now(timezone.utc).isoformat()
    db.add(SafetyQueueItem(
        case_id=case_id, severity="S1" if urgent else None, reason=reason,
        validated_at=validated_at.isoformat(), queue_received_at=received,
        queue_deadline=deadline.isoformat() if deadline else None,
    ))
    db.add(AuditEvent(case_id=case_id, event="s1_queued" if urgent else "safety_review_queued",
                      occurred_at=received))
    return deadline
