"""Prepare sensitive actions and save independent decisions before any effect."""

import json
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Literal, Self
from uuid import uuid4

from fastapi import HTTPException
from pydantic import Field, model_validator
from sqlalchemy import select

from ...agents.support import analyse_dispute
from ...ticket_ids import TICKET_ID_PATTERN, canonical_ticket_id, legacy_ticket_id
from ...contracts import Contract, Currency, Money
from ...models import (
    Account, ActionAudit, ActionProposal, Ticket, ReportOriginal, Role,
    SafetyQueueItem, SourceEvent, SuspensionReview,
)
from ...security.access import digest, permissions, session_account
from ...tools.mcp_server import binding, project
from ...tools.safety_review import evidence_version
from ..evidence.fares import calculate
from ..evidence.routes import Route
from ..evidence.search import fare_source

ActionType = Literal["refund", "deactivate_driver"]
REQUEST_SCOPE = {"refund": ("support", "support"), "deactivate_driver": ("safety", "safety_team")}
APPROVAL_GRANTS = {"refund": "refund_approval", "deactivate_driver": "trust_and_safety_lead"}

SUSPENSION_POLICY = "DEMO-SUSPENSION-v1 §3"
SUSPENSION_IMPACT = "Block new trips and retain trip history"
VERSION_PATTERN = r"^[0-9a-f]{64}$"


class Proposal(Contract):
    ticket_id: str = Field(pattern=TICKET_ID_PATTERN)
    action_type: ActionType
    target: str = Field(min_length=1, max_length=96)
    reason: Literal["verified_route_overcharge", "safety_investigation_pending"]
    evidence: tuple[str, ...] = Field(min_length=1, max_length=4)
    evidence_version: str = Field(pattern=VERSION_PATTERN)
    impact: str = Field(min_length=1, max_length=120)
    policy: str = Field(min_length=1, max_length=96)
    policy_version: str = Field(min_length=1, max_length=32)
    amount: Money | None = None
    currency: Currency | None = None

    @model_validator(mode="after")
    def check_amount(self) -> Self:
        if self.action_type == "refund":
            if not self.amount or not self.currency:
                raise ValueError("Refund requires a positive amount and currency")
        elif self.amount is not None or self.currency is not None:
            raise ValueError("Only refunds have an amount and currency")
        return self


class Decision(Contract):
    version: str = Field(pattern=VERSION_PATTERN)
    decision: Literal["approve", "reject"]
    # Reviewers choose a reason code. Free text could expose a restricted report.
    reason: Literal["evidence_and_policy_verified", "evidence_insufficient", "policy_not_applicable"]


def now():
    return datetime.now(timezone.utc).isoformat()


def audit(db, event, reason, *, actor=None, action=None):
    db.add(ActionAudit(actor_id=actor.id if actor else None,
                       action_id=action.id if action else None,
                       event=event, reason=reason, occurred_at=now()))


@contextmanager
def record_attempt(db, token, event):
    """Serialize the permission, evidence and decision checks with the write."""
    actor = None
    denial = None
    with db.begin():
        db.connection().exec_driver_sql("BEGIN IMMEDIATE")
        try:
            actor = session_account(db, digest(token))
            # Roll back a denied operation before writing its audit record.
            with db.begin_nested():
                yield actor
        except HTTPException as exc:
            denial = exc
            audit(db, event + "_denied", exc.detail, actor=actor,
                  action=getattr(exc, "action", None))
    if denial is not None:
        raise denial


def refund_draft(db, actor, ticket_id):
    if "support" not in permissions(actor):
        raise HTTPException(403, "request_grant_required")
    scope = binding(db, actor, "support", "fare_dispute", ticket_id)
    routes = {}
    # Reuse Support's deterministic reads and calculation. No model or index can set the amount.
    route = Route.from_summary(project(db, scope, "route_summary", routes))
    source = fare_source(db, scope)
    if route.issue or not source:
        raise ValueError
    summary = project(db, scope, "trip_summary", routes)
    fare = calculate(scope.trip_id, summary, route,
                     project(db, scope, "fare_breakdown", routes),
                     project(db, scope, "payment_status", routes))
    result = analyse_dispute(ticket_id, fare, trip_id=scope.trip_id, policy=source[0])
    if result["recommendation"] != "refund":
        raise ValueError
    meter = db.get(SourceEvent, ("fares", scope.trip_id)).payload
    policy = db.get(SourceEvent, ("policies", meter["policy_id"])).payload
    # The public payment reference is scoped to the trip's reconciled settlement.
    target = "PAY-" + scope.trip_id.removeprefix("T-")
    proposal = Proposal(ticket_id=ticket_id, action_type="refund", target=target,
                        reason="verified_route_overcharge", evidence=(scope.trip_id, target),
                        evidence_version=scope.evidence_version,
                        impact=f"Return {result['amount']} {result['currency']} to the rider",
                        policy=result["evidence"][1], policy_version=str(policy["version"]),
                        amount=result["amount"], currency=result["currency"])
    # Only scoped zones, reviewed clauses and numerical evidence may leave this review.
    trip = db.get(SourceEvent, ("trips", scope.trip_id)).payload
    report = db.get(ReportOriginal, ticket_id)
    return proposal, {
        "reported_at": report.reported_at, "submitted_type": report.submitted_type,
        "pickup_zone": summary["pickup_zone"], "dropoff_zone": summary["dropoff_zone"],
        "pickup_time": trip["pickup_time"], "dropoff_time": trip["dropoff_time"],
        "excess_km": result["excess_km"], "excess_pct": result["excess_pct"],
        "max_gap_seconds": route.max_gap_seconds, "samples": route.samples,
        "planned_seconds": route.planned_seconds, "actual_seconds": route.actual_seconds,
        "components": result["components"], "policy_clauses": source[1],
        "fare": result["fare_comparison"], "explanation": result["explanation"],
        "expected_km": str(route.expected_km),
        "actual_km": str(route.actual_km), "coverage_pct": route.gps_coverage_pct,
    }


def suspension_draft(db, actor, ticket_id):
    if actor.role != Role.ADMIN or "safety_team" not in permissions(actor):
        raise HTTPException(403, "request_grant_required")
    case = db.get(Ticket, ticket_id)
    if not case or case.deleted_at or case.access_label != "safety" or case.assigned_to != actor.id:
        raise PermissionError
    review = db.get(SuspensionReview, ticket_id)
    original = db.get(ReportOriginal, ticket_id)
    queued = db.get(SafetyQueueItem, ticket_id)
    # A Rider report, a licence mismatch or a Fraud flag alone cannot justify this proposal.
    if not review or not original or not queued:
        raise ValueError
    version = digest(json.dumps([review.reference, review.driver_id, review.reviewed_by,
                                 review.reviewed_at, evidence_version(queued, original)]))
    proposal = Proposal(ticket_id=ticket_id, action_type="deactivate_driver", target=review.driver_id,
                        reason="safety_investigation_pending", evidence=(review.reference,),
                        evidence_version=version, impact=SUSPENSION_IMPACT,
                        policy=SUSPENSION_POLICY, policy_version="1")
    return proposal, {"reviewed_at": review.reviewed_at, "reviewed_by": review.reviewed_by,
                      "policy_clauses": ["A documented Safety investigation must link the driver to the report. "
                                         "A separate Trust and Safety Lead must approve the temporary block. "
                                         "The block stops new trips and preserves trip history."]}


def draft(db, actor, ticket_id, action_type):
    proposal, _ = prepare_review(db, actor, ticket_id, action_type)
    return proposal


def prepare_review(db, actor, ticket_id, action_type):
    try:
        prepare = refund_draft if action_type == "refund" else suspension_draft
        return prepare(db, actor, ticket_id)
    except PermissionError:
        raise HTTPException(404, "record_unavailable") from None
    except (ValueError, KeyError, TypeError, ArithmeticError):
        raise HTTPException(409, "proposal_evidence_unavailable") from None


def submit(db, actor, proposal):
    current = draft(db, actor, proposal.ticket_id, proposal.action_type)
    if proposal != current:
        raise HTTPException(409, "proposal_changed")
    version = snapshot_version(current)
    # A retry of the same reviewed content returns its existing record.
    record = db.scalar(select(ActionProposal).where(
        ActionProposal.requested_by == actor.id, ActionProposal.version == version))
    if record is None:
        record = ActionProposal(id=str(uuid4()), ticket_id=current.ticket_id,
                                action_type=current.action_type, requested_by=actor.id,
                                version=version, snapshot=current.model_dump(mode="json"),
                                status="proposed", created_at=now())
        db.add(record)
        db.get(Ticket, current.ticket_id).status = "in_review"
        db.flush()
        audit(db, "proposed", current.reason, actor=actor, action=record)
    return view(record)


def snapshot_version(proposal):
    snapshot = proposal.model_dump(mode="json")
    # Keep the original digest format so existing approvals and retries keep their versions.
    snapshot["case_id"] = legacy_ticket_id(snapshot.pop("ticket_id"))
    return digest(json.dumps(snapshot, sort_keys=True))


def ticket_snapshot(record):
    snapshot = dict(record.snapshot)
    if "case_id" in snapshot:
        snapshot["ticket_id"] = snapshot.pop("case_id")
    snapshot["ticket_id"] = canonical_ticket_id(snapshot["ticket_id"])
    return snapshot


def view(record):
    return {**ticket_snapshot(record), "action_id": record.id, "version": record.version,
            "status": record.status, "requested_by": record.requested_by,
            "decision_by": record.decision_by, "decision_reason": record.decision_reason,
            "approved_by": record.decision_by if record.status in ("approved", "verified", "reversed") else None,
            "created_at": record.created_at, "decided_at": record.decided_at}


def review_details(db, record):
    """Return only confirmed evidence and the successful steps for this proposal."""
    events = db.execute(select(ActionAudit.event, ActionAudit.actor_id, ActionAudit.occurred_at)
                        .where(ActionAudit.action_id == record.id, ActionAudit.event.in_((
                            "proposed", "approved", "rejected", "withdrawn", "executed",
                            "verified", "notification_simulated", "reversed")))
                        .order_by(ActionAudit.id)).mappings().all()
    result = {"version": record.version, "status": record.status, "history": events, "evidence": None}
    requester = db.get(Account, record.requested_by)
    if not requester or not requester.active:
        return result
    try:
        current, evidence = prepare_review(db, requester, record.ticket_id, record.action_type)
    except HTTPException:
        return result
    # Never substitute today's fare or investigation for the submitted version.
    if record.version == snapshot_version(current) and ticket_snapshot(record) == current.model_dump(mode="json"):
        result["evidence"] = evidence
    return result


def may_decide(actor, action_type):
    return actor.role == Role.ADMIN and APPROVAL_GRANTS[action_type] in permissions(actor)


def withdraw(db, actor, record, version):
    """Cancel a pending request without granting the requester a reviewer decision."""
    if record is None or record.requested_by != actor.id or record.action_type not in REQUEST_SCOPE:
        raise HTTPException(404, "record_unavailable")
    ticket = db.get(Ticket, record.ticket_id)
    label, grant = REQUEST_SCOPE[record.action_type]
    if (grant not in permissions(actor) or not ticket or ticket.deleted_at
            or ticket.assigned_to != actor.id or ticket.access_label != label):
        raise HTTPException(403, "request_grant_required")
    if version != record.version:
        raise HTTPException(409, "stale_proposal")
    if record.status == "withdrawn":
        return view(record)
    if record.status != "proposed":
        raise HTTPException(409, "already_decided")
    record.status = "withdrawn"
    audit(db, "withdrawn", "requester_withdrew", actor=actor, action=record)
    return view(record)


def decide(db, actor, record, decision):
    def deny(status, reason):
        error = HTTPException(status, reason)
        error.action = record
        raise error

    if record is None:
        deny(404, "record_unavailable")
    if record.requested_by == actor.id:
        deny(403, "independent_approver_required")
    if not may_decide(actor, record.action_type):
        deny(403, "approval_grant_required")
    if decision.version != record.version:
        deny(409, "stale_proposal")
    approved = decision.decision == "approve"
    if approved != (decision.reason == "evidence_and_policy_verified"):
        deny(422, "decision_reason_mismatch")

    requester = db.get(Account, record.requested_by)
    try:
        current = draft(db, requester, record.ticket_id, record.action_type)
    except HTTPException:
        deny(409, "stale_proposal")
    if record.version != snapshot_version(current) or ticket_snapshot(record) != current.model_dump(mode="json"):
        deny(409, "stale_proposal")

    final_status = "approved" if approved else "rejected"
    if record.status != "proposed":
        if (record.status, record.decision_by, record.decision_reason) == (final_status, actor.id, decision.reason):
            return view(record)
        deny(409, "already_decided")
    record.status = final_status
    record.decision_by = actor.id
    record.decision_reason = decision.reason
    record.decided_at = now()
    audit(db, final_status, decision.reason, actor=actor, action=record)
    return view(record)
