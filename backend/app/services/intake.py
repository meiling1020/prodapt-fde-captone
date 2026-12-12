"""Validate demo reports and store the case, restricted original and audit together."""

import re
from datetime import datetime, timezone
from typing import Literal
from uuid import uuid4

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, StrictBool
from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.orm import Session

from ..models import Account, AuditEvent, Case, ReportOriginal, Role
from ..security.access import permissions
from ..security.privacy import rider_alias


class SafetyIndicators(BaseModel):
    """An unanswered question stays unknown rather than counting as a negative."""
    model_config = ConfigDict(extra="forbid")
    immediate_danger: StrictBool | None = None
    ongoing: StrictBool | None = None
    injury: StrictBool | None = None


class RiderReport(BaseModel):
    # Reject caller-supplied assignments, access labels, severity and case IDs.
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    rider_id: str = Field(pattern=r"^R-[A-Za-z0-9_-]{1,48}$")
    trip_id: str | None = Field(default=None, pattern=r"^T-[A-Za-z0-9_-]{1,48}$")
    type: Literal["fare_dispute", "route", "lost_item", "payment", "safety"]
    description: str = Field(min_length=1, max_length=2000, repr=False)
    reported_at: AwareDatetime
    safety_indicators: SafetyIndicators = Field(default_factory=SafetyIndicators)


# Fixed examples are synthetic. Only these exact inputs have repeatable demo IDs.
SAMPLES = {
    "C-101": RiderReport(
        rider_id="R-101", trip_id="T-101", type="fare_dispute",
        description="The driver took a longer route. I was quoted ₹380 but charged ₹640.",
        reported_at="2026-12-12T10:00:00Z",
    ),
    "C-202": RiderReport(
        rider_id="R-202", type="fare_dispute",
        description="I cannot get out of the vehicle safely right now.",
        reported_at="2026-12-12T12:30:00Z",
        safety_indicators=SafetyIndicators(immediate_danger=True),
    ),
}


class IntakeUnavailable(Exception):
    """No permitted demo reviewer is available to own this case."""


def requires_restricted_access(report: RiderReport) -> bool:
    """Screen every category before any support record is created."""
    # These demo signals only decide visibility. Severity and queue timing follow in RHC-004.
    if report.type == "safety" or any(report.safety_indicators.model_dump().values()):
        return True
    text = " ".join(report.description.lower().replace("’", "'").split())
    return bool(re.search(
        r"\b(?:unsafe|safety|danger|injur\w*|hurt|accident|crash\w*|assault\w*|"
        r"harass\w*|threat\w*|trapped|scared|not safe|locked in|"
        r"(?:cannot|can't|can not|unable to) (?:get out|exit|leave))\b", text
    ))


def sample_id(report: RiderReport) -> str | None:
    """Recognise only an exact match to a built-in example."""
    return next((key for key, value in SAMPLES.items() if report == value), None)


def record_report(db: Session, report: RiderReport) -> tuple[str, str]:
    """Stage a report in the caller's transaction. The caller commits before replying."""
    restricted = requires_restricted_access(report)
    label = "safety" if restricted else "support"
    category = "safety" if restricted else report.type
    # A submitted category cannot override a safety signal or choose the reviewer.
    owner = db.get(Account, "ADM-01" if restricted else "OP-01")
    grant = "safety_team" if restricted else "support"
    if not owner or grant not in permissions(owner) or (restricted and owner.role != Role.ADMIN):
        raise IntakeUnavailable

    case_id = sample_id(report) or f"C-{uuid4().hex}"
    # A previous setup may already have the C-101 case but no intake details.
    db.execute(insert(Case).values(
        id=case_id, assigned_to=owner.id, category=category, access_label=label
    ).on_conflict_do_nothing(index_elements=["id"]))
    case = db.get(Case, case_id)
    if (case.assigned_to, case.category, case.access_label) != (owner.id, category, label):
        raise IntakeUnavailable

    if db.get(ReportOriginal, case_id) is None:
        db.add(ReportOriginal(
            case_id=case_id, rider_alias=rider_alias(db, report.rider_id),
            # Preserve the submitted category even when safety overrides it.
            submitted_type=report.type, description=report.description,
            trip_id=report.trip_id, needs_trip_follow_up=report.trip_id is None,
            reported_at=report.reported_at.astimezone(timezone.utc).isoformat(),
            indicators=report.safety_indicators.model_dump(),
        ))
        # Use server time for the audit. The report time comes from the demo form.
        db.add(AuditEvent(case_id=case_id, event="report_received",
                          occurred_at=datetime.now(timezone.utc).isoformat()))

    message = "We received your fare complaint." if category == "fare_dispute" else "We received your report."
    return case_id, message
