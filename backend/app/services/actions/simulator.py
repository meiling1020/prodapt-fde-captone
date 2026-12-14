"""Apply and reverse approved effects in the local database only."""

from decimal import Decimal
from uuid import uuid4

from fastapi import HTTPException
from pydantic import Field
from sqlalchemy import select

from ...models import Account, ActionProposal, Refund, ReportOriginal, SuspensionEffect, Ticket
from . import approvals
from ..operations.ingest import evidence


class EffectRequest(approvals.Contract):
    version: str = Field(pattern=approvals.VERSION_PATTERN)


def apply(db, actor, action_id, request, *, reverse=False):
    """Run under the same write lock as approval to make retries and effects atomic."""
    record = db.get(ActionProposal, action_id)

    def deny(status, reason):
        error = HTTPException(status, reason)
        error.action = record
        raise error

    if not record:
        deny(404, "record_unavailable")
    if actor.id == record.requested_by or not approvals.may_decide(actor, record.action_type):
        deny(403, "effect_grant_required")
    if request.version != record.version:
        deny(409, "stale_proposal")

    refund = record.action_type == "refund"
    effect = (db.scalar(select(Refund).where(Refund.action_id == record.id))
              if refund else db.get(SuspensionEffect, record.id))
    ticket = db.get(Ticket, record.ticket_id)
    if not ticket or ticket.deleted_at:
        deny(404, "record_unavailable")

    if reverse:
        if record.status == "reversed" and effect and effect.reversed_at:
            return approvals.view(record)
        if record.status != "verified" or not effect or effect.reversed_at:
            deny(409, "effect_not_verified")
        effect.reversed_at = approvals.now()
        record.status = "reversed"
        ticket.status = "in_review"
        approvals.audit(db, "reversed", "simulated_effect_reversed", actor=actor, action=record)
        approvals.audit(db, "notification_simulated", "reversal_notice", actor=actor, action=record)
        return approvals.view(record)

    if record.status == "verified" and effect and not effect.reversed_at:
        return approvals.view(record)
    if record.status != "approved" or effect:
        deny(409, "action_not_approved")

    approver = db.get(Account, record.decision_by) if record.decision_by else None
    if not approver or not approver.active or not approvals.may_decide(approver, record.action_type):
        deny(409, "approval_unavailable")

    requester = db.get(Account, record.requested_by)
    if not requester or not requester.active:
        deny(409, "requester_unavailable")
    try:
        current = approvals.draft(db, requester, record.ticket_id, record.action_type)
    except HTTPException:
        deny(409, "stale_proposal")
    if record.version != approvals.snapshot_version(current) or (
        approvals.ticket_snapshot(record) != current.model_dump(mode="json")
    ):
        deny(409, "stale_proposal")

    timestamp = approvals.now()
    if refund:
        original = db.get(ReportOriginal, record.ticket_id)
        _, events = evidence(db, "payments", original.trip_id)
        # The rechecked draft requires exactly one reconciled settlement.
        settled = {(row["payment_id"], row["obligation"]) for row in events
                   if row["status"] == "settled"}
        if len(settled) != 1:
            deny(409, "settlement_unavailable")
        payment_id, _ = settled.pop()
        cents = int(Decimal(current.amount) * 100)
        effect = Refund(id=str(uuid4()), action_id=record.id, payment_id=payment_id,
                        trip_id=original.trip_id, amount_cents=cents, currency=current.currency,
                        occurred_at=timestamp)
    else:
        if not accepts_new_trips(db, current.target):
            deny(409, "driver_already_suspended")
        effect = SuspensionEffect(action_id=record.id, driver_id=current.target, occurred_at=timestamp)

    db.add(effect)
    db.flush()
    approvals.audit(db, "executed", "simulated_effect_applied", actor=actor, action=record)
    if refund:
        observed = db.get(Refund, effect.id, populate_existing=True)
        verified = observed and (observed.payment_id, observed.amount_cents, observed.currency) == (
            payment_id, cents, current.currency)
    else:
        verified = not accepts_new_trips(db, current.target)
    if not verified:
        # The attempt wrapper rolls the effect back and records only the safe failure code.
        deny(409, "effect_verification_failed")
    record.status = "verified"
    ticket.status = "resolved"
    approvals.audit(db, "verified", "simulated_effect_verified", actor=actor, action=record)
    approvals.audit(db, "notification_simulated", "effect_notice", actor=actor, action=record)
    return approvals.view(record)


def accepts_new_trips(db, driver_id):
    """Read the simulated eligibility state without changing trip history."""
    return db.scalar(select(SuspensionEffect.action_id).where(
        SuspensionEffect.driver_id == driver_id, SuspensionEffect.reversed_at.is_(None)
    ).limit(1)) is None
