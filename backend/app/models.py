"""Minimal identity and case records for the first protected workflow."""

from enum import StrEnum

from sqlalchemy import JSON, CheckConstraint, ForeignKey, Index, UniqueConstraint, text
from sqlalchemy.ext.mutable import MutableList
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class Role(StrEnum):
    """These are human login roles. The four software agents do not sign in."""
    SUPPORT = "Support Agent"
    ADMIN = "Admin"
    DRIVER = "Driver"
    RIDER = "Rider"


class Account(Base):
    __tablename__ = "accounts"

    id: Mapped[str] = mapped_column(primary_key=True)
    password_hash: Mapped[str]
    role: Mapped[str]
    # MutableList lets SQLAlchemy detect edits such as removing one grant in place.
    grants: Mapped[list[str]] = mapped_column(MutableList.as_mutable(JSON), default=list)
    active: Mapped[bool] = mapped_column(default=True)


class LoginSession(Base):
    """Each row represents one signed-in session. Deleting it invalidates its cookie."""
    __tablename__ = "login_sessions"

    token_hash: Mapped[str] = mapped_column(primary_key=True)
    account_id: Mapped[str] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"))
    expires_at: Mapped[int]


class Ticket(Base):
    """The access label limits the audience and assigned_to identifies the case owner."""
    __tablename__ = "tickets"

    id: Mapped[str] = mapped_column(primary_key=True)
    access_label: Mapped[str]
    assigned_to: Mapped[str | None] = mapped_column(ForeignKey("accounts.id"))
    category: Mapped[str]

    status: Mapped[str] = mapped_column(
        CheckConstraint("status IN ('open', 'in_review', 'resolved')"), server_default="open"
    )
    created_at: Mapped[str | None]
    deleted_at: Mapped[str | None]

    @property
    def title(self) -> str:
        # Use the trusted category instead of copying the rider's free text.
        return {"fare_dispute": "Fare dispute", "route": "Route complaint",
                "lost_item": "Lost item", "payment": "Payment issue",
                "safety": "Safety report"}.get(self.category, "Support ticket")


class IntakeTicketNumber(Base):
    """Allocate readable ticket numbers and remember keyed intake retries."""
    __tablename__ = "intake_ticket_numbers"
    __table_args__ = {"sqlite_autoincrement": True}

    number: Mapped[int] = mapped_column(primary_key=True)
    retry_token: Mapped[str | None] = mapped_column(unique=True)


class RiderAlias(Base):
    """Only restricted intake can link a synthetic rider reference to its alias."""
    __tablename__ = "restricted_rider_aliases"

    reference: Mapped[str] = mapped_column(primary_key=True)
    alias: Mapped[str] = mapped_column(unique=True)


class ReportOriginal(Base):
    """Keep the untrusted narrative separate from case summaries and audit data."""
    __tablename__ = "restricted_reports"

    ticket_id: Mapped[str] = mapped_column(ForeignKey("tickets.id"), primary_key=True)
    rider_alias: Mapped[str] = mapped_column(ForeignKey("restricted_rider_aliases.alias"))
    trip_id: Mapped[str | None]
    submitted_type: Mapped[str]
    needs_trip_follow_up: Mapped[bool]
    description: Mapped[str]
    reported_at: Mapped[str]
    indicators: Mapped[dict] = mapped_column(JSON)


class TicketReply(Base):
    """One private, simulated outcome message for a report."""
    __tablename__ = "restricted_ticket_replies"

    ticket_id: Mapped[str] = mapped_column(ForeignKey("restricted_reports.ticket_id"), primary_key=True)
    message: Mapped[str]
    sent_at: Mapped[str]


class AuditEvent(Base):
    """Record the event without copying the Rider's text or identifiers."""
    __tablename__ = "audit_events"

    id: Mapped[int] = mapped_column(primary_key=True)
    ticket_id: Mapped[str] = mapped_column(ForeignKey("tickets.id"))
    actor_id: Mapped[str | None] = mapped_column(ForeignKey("accounts.id"))
    event: Mapped[str]
    occurred_at: Mapped[str]


class TicketAssignmentAudit(Base):
    """Record which reviewer handed off a ticket and who received it."""
    __tablename__ = "ticket_assignment_audit"

    id: Mapped[int] = mapped_column(primary_key=True)
    ticket_id: Mapped[str] = mapped_column(ForeignKey("tickets.id"))
    actor_id: Mapped[str] = mapped_column(ForeignKey("accounts.id"))
    previous_assignee: Mapped[str | None] = mapped_column(ForeignKey("accounts.id"))
    assignee: Mapped[str] = mapped_column(ForeignKey("accounts.id"))
    occurred_at: Mapped[str]


class RestrictedSampleContact(Base):
    """Synthetic contact evidence seeded before the reserved sample ticket is replayed."""
    __tablename__ = "restricted_sample_contacts"

    ticket_id: Mapped[str] = mapped_column(primary_key=True)
    phone: Mapped[str]


class SafetyQueueItem(Base):
    """One durable queue entry per case, with the original routing deadline."""
    __tablename__ = "safety_queue"

    ticket_id: Mapped[str] = mapped_column(ForeignKey("tickets.id"), primary_key=True)
    severity: Mapped[str | None]
    reason: Mapped[str]
    validated_at: Mapped[str]
    queue_received_at: Mapped[str]
    queue_deadline: Mapped[str | None]
    # Opening the queue does not mean a person has acknowledged the case.
    human_acknowledged_at: Mapped[str | None]
    follow_up_ticket_id: Mapped[str | None] = mapped_column(ForeignKey("tickets.id"))


class SafetyReviewContext(Base):
    """Demo answers and verified evidence flags, separate from the rider submission."""
    __tablename__ = "restricted_safety_review_context"

    ticket_id: Mapped[str] = mapped_column(ForeignKey("safety_queue.ticket_id", ondelete="CASCADE"), primary_key=True)
    captured_at: Mapped[str]
    verified_completed_trip: Mapped[bool]
    owned_prior_receipt: Mapped[bool]
    demo_answers: Mapped[dict] = mapped_column(JSON, default=dict)


class SafetySeverityChange(Base):
    """Append-only human decisions, separate from original intake and acknowledgement."""
    __tablename__ = "safety_severity_changes"

    id: Mapped[int] = mapped_column(primary_key=True)
    ticket_id: Mapped[str] = mapped_column(ForeignKey("safety_queue.ticket_id"), index=True)
    actor_id: Mapped[str] = mapped_column(ForeignKey("accounts.id"))
    previous_severity: Mapped[str | None]
    severity: Mapped[str]
    reason: Mapped[str]
    occurred_at: Mapped[str]


class SafetyAdvisory(Base):
    """One protected screening result per case. Store no provider payload."""
    __tablename__ = "safety_advisories"

    ticket_id: Mapped[str] = mapped_column(ForeignKey("tickets.id"), primary_key=True)
    evidence_version: Mapped[str]
    mode: Mapped[str]
    status: Mapped[str]
    screened_at: Mapped[str]


class SourceEvent(Base):
    """Restricted input ledger. Only processed rows are available as evidence."""
    __tablename__ = "restricted_source_events"

    source: Mapped[str] = mapped_column(primary_key=True)
    reference: Mapped[str] = mapped_column(primary_key=True)
    fingerprint: Mapped[str]
    trip_id: Mapped[str | None] = mapped_column(index=True)
    event_time: Mapped[str | None]
    payload: Mapped[dict] = mapped_column(JSON)
    received_at: Mapped[str]
    processed_at: Mapped[str | None] = mapped_column(index=True)


class IncidentRevision(Base):
    """One protected, append-only record per observed change to an incident."""
    __tablename__ = "incident_revisions"

    incident_id: Mapped[str] = mapped_column(primary_key=True)
    version: Mapped[str] = mapped_column(primary_key=True)
    observed_at: Mapped[str]
    event: Mapped[str]
    alert_count: Mapped[int]
    ticket_count: Mapped[int]


class Driver(Base):
    __tablename__ = "drivers"

    id: Mapped[str] = mapped_column(primary_key=True)
    name: Mapped[str | None]


class StoredTrip(Base):
    """Trip fields used for relational ownership and coarse display."""
    __tablename__ = "trips"

    id: Mapped[str] = mapped_column(primary_key=True)
    driver_id: Mapped[str] = mapped_column(ForeignKey("drivers.id"), index=True)
    rider_id: Mapped[str]
    pickup_zone: Mapped[str]
    dropoff_zone: Mapped[str]
    request_time: Mapped[str]
    pickup_time: Mapped[str]
    dropoff_time: Mapped[str]
    provenance: Mapped[str]


class ServiceZone(Base):
    """A registered coarse zone. Unapproved codes stay out of responses."""
    __tablename__ = "service_zones"

    city: Mapped[str] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(primary_key=True)


class TripSource(Base):
    __tablename__ = "trip_sources"

    provenance: Mapped[str] = mapped_column(primary_key=True)
    city: Mapped[str]
    prefix: Mapped[bool] = mapped_column(default=False)


class DriverEarning(Base):
    """An earnings entry inherits its owner from the published trip."""
    __tablename__ = "driver_earnings"

    id: Mapped[str] = mapped_column(primary_key=True)
    trip_id: Mapped[str] = mapped_column(ForeignKey("trips.id"), index=True)
    amount_minor: Mapped[int] = mapped_column(CheckConstraint("amount_minor >= 0"))
    currency: Mapped[str]


class AccessAudit(Base):
    """Record access denials for workflows that do not have a ticket."""
    __tablename__ = "access_audit"

    id: Mapped[int] = mapped_column(primary_key=True)
    actor_id: Mapped[str | None] = mapped_column(ForeignKey("accounts.id"))
    event: Mapped[str]
    resource: Mapped[str]
    reason: Mapped[str]
    occurred_at: Mapped[str]


class TraceEvent(Base):
    """Operational measurements contain fixed codes and server-known references only."""
    __tablename__ = "trace_events"
    __table_args__ = (UniqueConstraint("stage", "ticket_id", "incident_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    ticket_id: Mapped[str | None] = mapped_column(ForeignKey("tickets.id"), index=True)
    incident_id: Mapped[str | None]
    stage: Mapped[str]
    outcome: Mapped[str]
    occurred_at: Mapped[str] = mapped_column(index=True)
    duration_ms: Mapped[int | None]
    provider: Mapped[str | None]
    tokens: Mapped[int | None]
    cost_microusd: Mapped[int | None]


class DriverReview(Base):
    """A separate assignment for compliance. Never expose the original driver ID."""
    __tablename__ = "restricted_driver_reviews"

    id: Mapped[str] = mapped_column(primary_key=True)
    assigned_to: Mapped[str | None] = mapped_column(ForeignKey("accounts.id"))
    driver_id: Mapped[str]
    evidence_version: Mapped[str]
    document_count: Mapped[int]


class DriverLicence(Base):
    """Digest-bound synthetic original, read only inside the compliance boundary."""
    __tablename__ = "restricted_driver_licences"
    __table_args__ = (UniqueConstraint("review_id", "slot"),)

    id: Mapped[str] = mapped_column(primary_key=True)
    review_id: Mapped[str] = mapped_column(ForeignKey("restricted_driver_reviews.id"))
    slot: Mapped[str]
    fingerprint: Mapped[str]
    image: Mapped[bytes]


class LicenceApproval(Base):
    """An assigned human approved one version of a licence review."""
    __tablename__ = "licence_approvals"
    __table_args__ = (UniqueConstraint("review_id", "evidence_version"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    review_id: Mapped[str] = mapped_column(ForeignKey("restricted_driver_reviews.id"))
    evidence_version: Mapped[str]
    approved_by: Mapped[str] = mapped_column(ForeignKey("accounts.id"))
    approved_at: Mapped[str]


class LicenceRejection(Base):
    """An assigned human rejected one version of a licence review."""
    __tablename__ = "licence_rejections"
    __table_args__ = (UniqueConstraint("review_id", "evidence_version"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    review_id: Mapped[str] = mapped_column(ForeignKey("restricted_driver_reviews.id"))
    evidence_version: Mapped[str]
    rejected_by: Mapped[str] = mapped_column(ForeignKey("accounts.id"))
    rejected_at: Mapped[str]


class ToolAudit(Base):
    """Record only server-known metadata, even for malformed or denied calls."""
    __tablename__ = "tool_audit"

    id: Mapped[int] = mapped_column(primary_key=True)
    occurred_at: Mapped[str]
    actor_id: Mapped[str | None]
    tool: Mapped[str]
    allowed: Mapped[bool]


class GPSReview(Base):
    """Protected trace of one Support request, Fraud response and final disposition."""
    __tablename__ = "gps_reviews"

    id: Mapped[int] = mapped_column(primary_key=True)
    ticket_id: Mapped[str] = mapped_column(ForeignKey("tickets.id"))
    actor_id: Mapped[str] = mapped_column(ForeignKey("accounts.id"))
    occurred_at: Mapped[str]
    request: Mapped[dict] = mapped_column(JSON)
    finding: Mapped[dict] = mapped_column(JSON)
    disposition: Mapped[str]


class SuspensionReview(Base):
    """A documented Safety review binds the driver to the restricted case."""
    __tablename__ = "restricted_suspension_reviews"

    ticket_id: Mapped[str] = mapped_column(ForeignKey("tickets.id"), primary_key=True)
    reference: Mapped[str] = mapped_column(unique=True)
    driver_id: Mapped[str]
    reviewed_by: Mapped[str] = mapped_column(ForeignKey("accounts.id"))
    reviewed_at: Mapped[str]


class ActionProposal(Base):
    """An immutable proposal snapshot with a separate human decision."""
    __tablename__ = "action_proposals"
    __table_args__ = (
        UniqueConstraint("requested_by", "version"),
        CheckConstraint("decision_by IS NULL OR decision_by <> requested_by"),
    )

    id: Mapped[str] = mapped_column(primary_key=True)
    ticket_id: Mapped[str] = mapped_column(ForeignKey("tickets.id"))
    action_type: Mapped[str]
    requested_by: Mapped[str] = mapped_column(ForeignKey("accounts.id"))
    version: Mapped[str]
    snapshot: Mapped[dict] = mapped_column(JSON)
    status: Mapped[str]
    created_at: Mapped[str]
    decision_by: Mapped[str | None] = mapped_column(ForeignKey("accounts.id"))
    decision_reason: Mapped[str | None]
    decided_at: Mapped[str | None]


class Refund(Base):
    """One simulated credit linked to the exact settlement and approved action."""
    __tablename__ = "refunds"

    id: Mapped[str] = mapped_column(primary_key=True)
    action_id: Mapped[str] = mapped_column(ForeignKey("action_proposals.id"), unique=True)
    payment_id: Mapped[str]
    trip_id: Mapped[str] = mapped_column(index=True)
    amount_cents: Mapped[int] = mapped_column(CheckConstraint("amount_cents > 0"))
    currency: Mapped[str]
    occurred_at: Mapped[str]
    reversed_at: Mapped[str | None]


class SuspensionEffect(Base):
    """Local dispatch eligibility change. Past trips and driver evidence stay intact."""
    __tablename__ = "suspension_effects"
    __table_args__ = (Index("one_active_driver_suspension", "driver_id", unique=True,
                            sqlite_where=text("reversed_at IS NULL")),)

    action_id: Mapped[str] = mapped_column(ForeignKey("action_proposals.id"), primary_key=True)
    driver_id: Mapped[str]
    occurred_at: Mapped[str]
    reversed_at: Mapped[str | None]


class ActionAudit(Base):
    """Audit known IDs and reason codes, even if no action or actor exists."""
    __tablename__ = "action_audit"

    id: Mapped[int] = mapped_column(primary_key=True)
    action_id: Mapped[str | None] = mapped_column(ForeignKey("action_proposals.id"))
    actor_id: Mapped[str | None] = mapped_column(ForeignKey("accounts.id"))
    event: Mapped[str]
    reason: Mapped[str]
    occurred_at: Mapped[str]


class RevealAudit(Base):
    """Record safe references and purpose codes for UI-only reveals."""
    __tablename__ = "reveal_audit"

    id: Mapped[int] = mapped_column(primary_key=True)
    actor_id: Mapped[str | None] = mapped_column(ForeignKey("accounts.id"))
    resource_ref: Mapped[str | None]
    field: Mapped[str]
    purpose: Mapped[str]
    outcome: Mapped[str]
    occurred_at: Mapped[str]


class RiderFeedback(Base):
    """One private decision per delivered reply, preserved across reopenings."""
    __tablename__ = "restricted_rider_feedback"

    ticket_id: Mapped[str] = mapped_column(ForeignKey("restricted_reports.ticket_id"), primary_key=True)
    sent_at: Mapped[str] = mapped_column(primary_key=True)
    message: Mapped[str]
    resolved: Mapped[bool]
    comment: Mapped[str]
    created_at: Mapped[str]
