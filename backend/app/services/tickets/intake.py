"""Validate demo reports and store the case, restricted original and audit together."""

import json
import logging
from datetime import datetime, timezone
from typing import Literal
from uuid import NAMESPACE_URL, uuid5

from pydantic import AliasChoices, AwareDatetime, BaseModel, ConfigDict, Field, StrictBool, field_validator
from sqlalchemy import select
from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.orm import Session

from ...contracts import CaseType
from ...ticket_ids import NUMBERED_TICKET_ID, TICKET_ID_PATTERN, canonical_ticket_id, legacy_ticket_id
from ...models import Account, AuditEvent, IntakeTicketNumber, Ticket, ReportOriginal, SafetyAdvisory, SourceEvent
from ...security.access import digest, permissions
from ...security.privacy import rider_alias
from ...settings import SAMPLE_DIR
from .safety_assignment import safety_reviewer
from .triage import REASON_SEVERITY, assess, enqueue

REPORT_TRIP_SOURCES = {
    "fare_dispute": "disputes",
    "route": "disputes",
    "payment": "payment_report_links",
    "lost_item": "lost_item_report_links",
}


class SafetyIndicators(BaseModel):
    """An unanswered question stays unknown rather than counting as a negative."""
    model_config = ConfigDict(extra="forbid")
    immediate_danger: StrictBool | None = None
    ongoing: StrictBool | None = None
    injury: StrictBool | None = None
    safe_now: StrictBool | None = None
    incident_kind: Literal["physical_harm", "threat", "unsafe_driving", "other"] | None = None
    new_safety_concern: StrictBool | None = None


def indicator_fields(indicators: dict) -> dict:
    # Keep the original fields on old receipts and omit unanswered additions on replay.
    original = ("immediate_danger", "ongoing", "injury")
    return {key: indicators.get(key) for key in SafetyIndicators.model_fields
            if key in original or indicators.get(key) is not None}


def report_fields(report: ReportOriginal) -> dict:
    """Project report metadata after the caller has checked access to the ticket."""
    return {"submitted_type": report.submitted_type, "reported_at": report.reported_at,
            "indicators": indicator_fields(report.indicators)}


class ReportForm(BaseModel):
    # Reject caller-supplied assignments, access labels, severity and case IDs.
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    trip_id: str | None = Field(default=None, pattern=r"^T-[A-Za-z0-9_-]{1,48}$")
    type: CaseType
    follow_up_ticket_id: str | None = Field(default=None,
        validation_alias=AliasChoices("follow_up_ticket_id", "follow_up_case_id"), pattern=TICKET_ID_PATTERN)
    @field_validator("follow_up_ticket_id", mode="before")
    @classmethod
    def normalize_follow_up(cls, value):
        return canonical_ticket_id(value) if isinstance(value, str) else value

    description: str = Field(min_length=1, max_length=2000, repr=False)
    reported_at: AwareDatetime
    safety_indicators: SafetyIndicators = Field(default_factory=SafetyIndicators)


class RiderReport(ReportForm):
    # Trusted operator and import paths can provide the rider reference explicitly.
    rider_id: str = Field(pattern=r"^R-[A-Za-z0-9_-]{1,48}$")


SAMPLES = {
    canonical_ticket_id(key): RiderReport.model_validate(report)
    for key, report in json.loads((SAMPLE_DIR / "reports.json").read_text(encoding="utf-8")).items()
}


class IntakeUnavailable(Exception):
    """The ticket could not be admitted or assigned."""


class ReplayConflict(Exception):
    """An operator reused a report key with different input."""


def sample_id(report: RiderReport) -> str | None:
    """Recognise only an exact match to a built-in example."""
    return next((key for key, value in SAMPLES.items() if report == value), None)


def allocate_ticket_id(db: Session, replay_key: str | None) -> str:
    """Reserve a number in the same SQLite write transaction as the report."""
    retry_token = uuid5(NAMESPACE_URL, replay_key).hex if replay_key else None
    if retry_token:
        number = db.scalar(select(IntakeTicketNumber.number).where(IntakeTicketNumber.retry_token == retry_token))
        if number is not None:
            # A database made before the bounded allocator may still have older IDs.
            return f"TKT-{number:03d}"
        # A retry can arrive after an upgrade from the UUID-based intake.
        legacy_id = f"TKT-{retry_token}"
        if db.get(Ticket, legacy_id) is not None:
            return legacy_id

    while True:
        number = db.scalar(insert(IntakeTicketNumber).values(retry_token=None).returning(IntakeTicketNumber.number))
        if number > 99_999:
            raise IntakeUnavailable
        ticket_id = NUMBERED_TICKET_ID.validate_python(f"TKT-{number:03d}")
        # The optional Bengaluru examples are loaded after their incident trips.
        if 601 <= number <= 607:
            continue
        if db.get(Ticket, ticket_id) is None and ticket_id not in SAMPLES:
            if retry_token:
                db.get(IntakeTicketNumber, number).retry_token = retry_token
            return ticket_id


def publish_report_trip_link(db: Session, ticket_id: str, report: RiderReport, at: datetime) -> None:
    """Publish a link after the caller has verified the trip and rider association."""
    link = dict(ticket_id=ticket_id, access_label="support", evidence_version="rider-intake-v1")
    clock = at.isoformat()
    db.execute(insert(SourceEvent).values(
        source=REPORT_TRIP_SOURCES[report.type], reference=ticket_id,
        fingerprint=digest(json.dumps([link, report.trip_id], sort_keys=True)), trip_id=report.trip_id,
        event_time=report.reported_at.astimezone(timezone.utc).isoformat(), payload=link,
        received_at=clock, processed_at=clock,
    ).on_conflict_do_nothing(index_elements=["source", "reference"]))


def owned_report_trip(db: Session, trip_id: str, rider_id: str) -> SourceEvent | None:
    trip = db.get(SourceEvent, ("trips", trip_id))
    if trip and trip.processed_at and trip.trip_id == trip_id and trip.payload.get("rider_id") == rider_id:
        return trip
    return None


def completed_report_trip(db: Session, report: RiderReport, validated_at: datetime) -> bool:
    trip = owned_report_trip(db, report.trip_id, report.rider_id) if report.trip_id else None
    return trip_completed_before(trip, report.reported_at, validated_at)


def trip_completed_before(trip: SourceEvent | None, reported_at: datetime, validated_at: datetime) -> bool:
    dropoff = trip.payload.get("dropoff_time") if trip else None
    if not isinstance(dropoff, str):
        return False
    try:
        completed_at = datetime.fromisoformat(dropoff)
    except ValueError:
        return False
    return completed_at.utcoffset() is not None and completed_at <= min(reported_at, validated_at)


def record_report(
    db: Session, report: RiderReport, *, validated_at: datetime | None = None,
    replay_key: str | None = None, source_ticket_id: str | None = None,
    allow_sample_replay: bool = True,
    verified_rider_trip: bool = False,
) -> tuple[str, str, datetime | None]:
    """Stage a report in the caller's transaction. The caller commits before replying."""
    validated_at = validated_at or datetime.now(timezone.utc)
    reason = assess(report)
    if reason == "needs_review" and verified_rider_trip and completed_report_trip(db, report, validated_at):
        reason = assess(report, completed_trip=True)
    alias = rider_alias(db, report.rider_id)
    linked_safety_case = None
    if reason == "safety_follow_up":
        # A public reference never proves ownership or exposes the prior case.
        linked_safety_case = db.scalar(select(Ticket.id).join(ReportOriginal)
            .where(Ticket.id == report.follow_up_ticket_id, Ticket.access_label == "safety", Ticket.deleted_at.is_(None),
                   ReportOriginal.rider_alias == alias))
        if not linked_safety_case:
            reason = "needs_review"
    restricted = reason is not None
    label = "safety" if restricted else "support"
    category = "safety" if restricted else report.type
    # A submitted category cannot override a safety signal or choose the reviewer.
    owner = safety_reviewer(db, linked_safety_case) if restricted else db.get(Account, "OP-01")
    if not restricted and owner and "support" not in permissions(owner):
        owner = None
    owner_id = owner.id if owner else None

    sample = sample_id(report) if allow_sample_replay else None
    ticket_id = canonical_ticket_id(source_ticket_id) if source_ticket_id else (
        sample or allocate_ticket_id(db, replay_key)
    )
    # Existing legacy cases can be replayed, but new IDs must be numeric.
    if db.get(Ticket, ticket_id) is None:
        NUMBERED_TICKET_ID.validate_python(ticket_id)
    original = db.get(ReportOriginal, ticket_id)
    if not restricted and owner is None and original is None:
        raise IntakeUnavailable
    # A previous setup may already have the TKT-101 case but no intake details.
    db.execute(insert(Ticket).values(
        id=ticket_id, assigned_to=owner_id, category=category, access_label=label,
        created_at=validated_at.isoformat()
    ).on_conflict_do_nothing(index_elements=["id"]))
    case = db.get(Ticket, ticket_id)
    fields = dict(
        rider_alias=alias, submitted_type=report.type,
        description=report.description, trip_id=report.trip_id,
        reported_at=report.reported_at.astimezone(timezone.utc).isoformat(),
        indicators=indicator_fields(report.safety_indicators.model_dump()),
    )
    if report.follow_up_ticket_id:
        fields["indicators"]["follow_up_case_id"] = legacy_ticket_id(report.follow_up_ticket_id)
    if original and any(getattr(original, key) != value for key, value in fields.items()):
        raise ReplayConflict
    message = "We received your fare complaint." if category == "fare_dispute" else "We received your report."
    if original and case.access_label == "safety" and not restricted:
        advisory = db.get(SafetyAdvisory, ticket_id)
        if advisory and advisory.status == "flagged":
            return case.id, message, None
    # A replay validates the original submission and preserves its current assignment.
    if (case.category, case.access_label) != (category, label) or (
        original is None and not restricted and case.assigned_to != owner_id
    ):
        raise IntakeUnavailable

    if (verified_rider_trip and report.trip_id and not case.deleted_at
            and label == "support" and category in REPORT_TRIP_SOURCES):
        # Publish the verified association atomically. The original complaint stays restricted.
        publish_report_trip_link(db, ticket_id, report, validated_at)

    if original is None:
        if case.created_at is None:
            case.created_at = validated_at.isoformat()
        if owner is None:
            logging.getLogger(__name__).error("Safety queue needs reviewer coverage")
            db.add(AuditEvent(ticket_id=ticket_id, event="safety_assignment_pending",
                              occurred_at=validated_at.isoformat()))
        db.add(ReportOriginal(ticket_id=ticket_id, needs_trip_follow_up=report.trip_id is None, **fields))
        db.add(AuditEvent(ticket_id=ticket_id, event="report_received",
                          occurred_at=validated_at.isoformat()))
        if REASON_SEVERITY.get(reason) != "S1":
            # Only the separate worker can turn this marker into a model request.
            db.execute(insert(SafetyAdvisory).values(
                ticket_id=ticket_id, evidence_version="", mode="rules_only", status="pending", screened_at=""
            ).on_conflict_do_nothing(index_elements=["ticket_id"]))
    elif restricted:
        # An older demo database may have a report but no queue yet.
        # Preserve the original intake time so replay cannot hide a late escalation.
        first_seen = db.scalar(select(AuditEvent.occurred_at).where(
            AuditEvent.ticket_id == ticket_id, AuditEvent.event == "report_received"
        ))
        if first_seen:
            validated_at = datetime.fromisoformat(first_seen)

    deadline = enqueue(db, ticket_id, reason, validated_at, follow_up_ticket_id=linked_safety_case) if reason else None
    # The caller commits before displaying the ID from this ticket row.
    return case.id, message, deadline
