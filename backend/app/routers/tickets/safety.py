"""Restricted queue for assigned reviewers and cases awaiting assignment."""

from datetime import datetime, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ...agents.safety import answer_question, review, snapshot
from ...database import get_db
from ...models import Account, AuditEvent, ReportOriginal, RestrictedSampleContact, Role, SafetyAdvisory, SafetyQueueItem, SafetyReviewContext, SafetySeverityChange, SuspensionReview, Ticket
from ...security.regions import ticket_scope
from ...security.access import COOKIE, current_account, digest, permissions, session_account
from ...services.audit import record_access_denial
from ...services.tickets import severity_suggestion
from ...tools.safety_review import evidence_version
from ..auth import require_same_origin
from ...services.tickets.intake import SafetyIndicators, indicator_fields, report_fields
from ...services.tickets.triage import POLICY, REASON_SEVERITY, assess_signals, deadline_for, policy_steps, policy_summary

router = APIRouter()


def safety_admin(account: Account) -> Account:
    if account.role != Role.ADMIN or "safety_team" not in permissions(account):
        raise HTTPException(403, "Access denied")
    return account


def safety_reader(account: Account = Depends(current_account), db: Session = Depends(get_db)) -> Account:
    try:
        return safety_admin(account)
    except HTTPException:
        record_access_denial(db, "safety_queue", "permission_required", account.id)
        raise


@router.get("/safety")
def safety_queue(account: Account = Depends(safety_reader), db: Session = Depends(get_db)):
    """Show urgent cases first. A read never acknowledges or changes a case."""
    return {"items": visible_safety_items(account, db)}


def severity_version():
    return select(func.coalesce(func.max(SafetySeverityChange.id), 0)).where(
        SafetySeverityChange.ticket_id == SafetyQueueItem.ticket_id
    ).correlate(SafetyQueueItem).scalar_subquery()


def safety_reviewers(db):
    return [reviewer.id for reviewer in db.scalars(select(Account).where(Account.role == Role.ADMIN))
            if reviewer.active and "safety_team" in permissions(reviewer)]


def queue_scope(db, account, eligible):
    return (ticket_scope(db), Ticket.deleted_at.is_(None), Ticket.access_label == "safety",
            (Ticket.assigned_to == account.id) | Ticket.assigned_to.is_(None) | Ticket.assigned_to.not_in(eligible))


def review_candidates(db, actor):
    return (select(SafetyQueueItem, ReportOriginal)
            .join(Ticket, Ticket.id == SafetyQueueItem.ticket_id)
            .join(ReportOriginal, ReportOriginal.ticket_id == Ticket.id)
            .where(*queue_scope(db, actor, safety_reviewers(db)), SafetyQueueItem.severity.is_(None)))


def classification_inputs(db, item, original):
    if not isinstance(original.indicators, dict):
        raise ValueError("Missing indicators")
    completed, owned = severity_suggestion.verified_context(db, original, item)
    answers = severity_suggestion.review_indicators(original, db.get(SafetyReviewContext, item.ticket_id))
    signals = SafetyIndicators.model_validate(indicator_fields(answers))
    supplied = bool(item.follow_up_ticket_id or original.indicators.get("follow_up_case_id")
                    or original.indicators.get("follow_up_ticket_id"))
    reason = assess_signals(original.submitted_type, original.description, signals, supplied,
                            completed_trip=completed)
    if reason == "safety_follow_up" and not owned:
        reason = "needs_review"
    context = severity_suggestion.context_fields(answers, completed, owned)
    return (evidence_version(item, original), reason,
            severity_suggestion.projected_description(original.description), context)


def batch_inputs(db, request, ids):
    actor = safety_admin(session_account(db, digest(request.cookies.get(COOKIE, ""))))
    rows = review_candidates(db, actor).where(SafetyQueueItem.ticket_id.in_(ids))
    for item, original in db.execute(rows):
        try:
            inputs = classification_inputs(db, item, original)
        except ValueError:
            inputs = None
        yield item, inputs


@router.post("/safety/reclassify-review", dependencies=[Depends(require_same_origin)])
def reclassify_review(request: Request, db: Session = Depends(get_db)):
    actor_id = None
    checked = updated = 0
    try:
        with db.begin():
            actor = current_account(request, db)
            actor_id = actor.id
            safety_admin(actor)
            ids = db.scalars(review_candidates(db, actor).with_only_columns(
                SafetyQueueItem.ticket_id, maintain_column_froms=True)).all()

        model_updates = unavailable = 0
        for start in range(0, len(ids), 25):
            batch = ids[start:start + 25]
            with db.begin():
                snapshots = {item.ticket_id: inputs for item, inputs in batch_inputs(db, request, batch)}

            # No database transaction or SQLite writer lock during local inference.
            decisions = {}
            for ticket_id, inputs in snapshots.items():
                checked += 1
                if inputs is None:
                    unavailable += 1
                    continue
                _, reason, text, context = inputs
                try:
                    prediction = severity_suggestion.classify(text, context, timeout=1)
                except severity_suggestion.ScoringUnavailable:
                    unavailable += 1
                    prediction = None
                # A clear intake rule (especially immediate danger) takes priority.
                if reason in REASON_SEVERITY:
                    decisions[ticket_id] = (REASON_SEVERITY[reason], reason)
                elif prediction in severity_suggestion.LEVELS:
                    decisions[ticket_id] = (prediction, "local_model")

            if not decisions:
                continue
            with db.begin():
                db.connection().exec_driver_sql("BEGIN IMMEDIATE")
                # Recheck session, scope, null severity and unchanged evidence before writing.
                for item, inputs in batch_inputs(db, request, list(decisions)):
                    if inputs != snapshots[item.ticket_id]:
                        continue
                    item.severity, item.reason = decisions[item.ticket_id]
                    via_model = item.reason == "local_model"
                    model_updates += int(via_model)
                    event = "safety_model_reclassified_" if via_model else "safety_reclassified_"
                    db.add(AuditEvent(ticket_id=item.ticket_id, actor_id=actor_id,
                                      event=event + item.severity.lower(),
                                      occurred_at=datetime.now(timezone.utc).isoformat()))
                    updated += 1
        return {"checked": checked, "updated": updated, "unresolved": checked - updated,
                "model_updates": model_updates, "unavailable": unavailable}
    except HTTPException as error:
        if error.status_code in (401, 403):
            record_access_denial(db, "safety_queue", "permission_required", actor_id)
        raise


def visible_safety_items(account: Account, db: Session):
    safety_admin(account)
    # Project the missing-trip flag and review availability without loading their contents.
    eligible = safety_reviewers(db)
    rows = db.execute(
        select(SafetyQueueItem, ReportOriginal.needs_trip_follow_up, Ticket, SafetyAdvisory.status,
               SuspensionReview.ticket_id.is_not(None), severity_version())
        .join(Ticket, SafetyQueueItem.ticket_id == Ticket.id)
        .join(ReportOriginal, ReportOriginal.ticket_id == Ticket.id)
        .outerjoin(SafetyAdvisory, SafetyAdvisory.ticket_id == Ticket.id)
        .outerjoin(SuspensionReview, SuspensionReview.ticket_id == Ticket.id)
        .where(*queue_scope(db, account, eligible))
        .order_by((SafetyQueueItem.severity == "S1").desc().nulls_last(),
                  SafetyQueueItem.queue_deadline.asc().nulls_last(), SafetyQueueItem.validated_at)
    )
    items = []
    for item, missing_trip, ticket, advisory, has_driver_review, revision in rows:
        owner = ticket.assigned_to
        target = deadline_for(datetime.fromisoformat(item.validated_at), item.severity, review=True)
        related = db.scalar(select(Ticket).where(Ticket.id == item.follow_up_ticket_id, ticket_scope(db))) if item.follow_up_ticket_id else None
        items.append({
            "ticket_id": item.ticket_id, "severity": item.severity, "severity_version": revision,
            "title": ticket.title, "category": ticket.category, "status": ticket.status, "created_at": ticket.created_at,
            "reason": "needs_review" if item.reason == "advisory_review" and owner != account.id else item.reason,
            "validated_at": item.validated_at, "queue_received_at": item.queue_received_at,
            "queue_deadline": item.queue_deadline, "review_target": target.isoformat() if target else None,
            "human_acknowledged_at": item.human_acknowledged_at, "needs_trip_follow_up": missing_trip,
            "assigned_to_me": owner == account.id,
            "can_propose_suspension": owner == account.id and has_driver_review,
            "claimable": owner not in eligible,
            "follow_up_ticket_id": related.id if related and related.access_label == "safety"
            and related.assigned_to == account.id and not related.deleted_at else None,
            "advisory": advisory if owner == account.id and advisory in ("flagged", "unavailable") else None,
            "policy": POLICY, "policy_summary": policy_summary(item.severity),
            "next_15_minutes": policy_steps(item.severity, missing_trip, owner in eligible,
                                            prior_link_verified=bool(item.follow_up_ticket_id)),
        })
    return items


@router.get("/safety/{ticket_id}/report")
def safety_report(ticket_id: str, account: Account = Depends(safety_reader), db: Session = Depends(get_db)):
    report = db.scalar(select(ReportOriginal).join(Ticket, Ticket.id == ReportOriginal.ticket_id)
                       .join(SafetyQueueItem, SafetyQueueItem.ticket_id == Ticket.id)
                       .where(Ticket.id == ticket_id, Ticket.access_label == "safety",
                              Ticket.deleted_at.is_(None), Ticket.assigned_to == account.id))
    if report is None:
        record_access_denial(db, "safety_report", "assignment_check_failed", account.id)
        raise HTTPException(404, "Report unavailable")
    fields = report_fields(report)
    context = db.get(SafetyReviewContext, ticket_id)
    if context:
        fields["indicators"] = indicator_fields(severity_suggestion.review_indicators(report, context))
        fields["review_context"] = {
            "captured_at": context.captured_at,
            "synthetic_answers": bool(context.demo_answers),
            "verified_completed_trip": context.verified_completed_trip,
            "owned_prior_receipt": context.owned_prior_receipt,
        }
    if "phone_unmask" in permissions(account):
        fields["phone_available"] = db.scalar(select(RestrictedSampleContact.ticket_id).where(
            RestrictedSampleContact.ticket_id == ticket_id,
            func.trim(RestrictedSampleContact.phone) != "",
        )) is not None
    return fields


def suggestion_snapshot(engine, token_hash, ticket_id):
    with Session(engine) as db:
        account = session_account(db, token_hash)
        try:
            safety_admin(account)
        except HTTPException:
            record_access_denial(db, "safety_suggestion", "permission_required", account.id)
            raise
        ticket = db.get(Ticket, ticket_id)
        queue = db.get(SafetyQueueItem, ticket_id)
        if (not ticket or ticket.deleted_at or ticket.access_label != "safety" or not queue
                or ticket.assigned_to != account.id):
            record_access_denial(db, "safety_suggestion", "assignment_check_failed", account.id)
            raise HTTPException(404, "Report unavailable")
        if not severity_suggestion.eligible(queue):
            return None
        current = snapshot(db, ticket_id)
        if not current:
            return None
        version, _, original, _ = current
        return version, severity_suggestion.reviewer_inputs(db, original, queue)


@router.get("/safety/{ticket_id}/severity-suggestion")
def safety_severity_suggestion(ticket_id: str, request: Request, response: Response):
    response.headers["Cache-Control"] = "no-store"
    engine = request.app.state.engine
    token_hash = digest(request.cookies.get(COOKIE, ""))
    current = suggestion_snapshot(engine, token_hash, ticket_id)
    if current is None:
        return {"suggestion": None}
    _, inputs = current
    suggestion = severity_suggestion.suggest(*inputs)
    # The session is closed during inference. Recheck live access, status and evidence.
    if suggestion is not None and suggestion_snapshot(engine, token_hash, ticket_id) != current:
        suggestion = None
    return {"suggestion": suggestion}


@router.get("/safety/{ticket_id}/guidance", dependencies=[Depends(safety_reader)])
async def safety_guidance(ticket_id: str, request: Request):
    """Use the optional MCP review without making the queue itself depend on it."""
    return await review(request.app.state.engine, request.cookies[COOKIE], ticket_id)


class SafetyQuestion(BaseModel):
    previous_topic: Literal["severity", "severity_reason", "steps", "acknowledgement"] | None = None
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    question: str = Field(min_length=1, max_length=1000, repr=False)


@router.post("/safety/{ticket_id}/chat", dependencies=[Depends(require_same_origin), Depends(safety_reader)])
async def safety_chat(ticket_id: str, body: SafetyQuestion, request: Request):
    # The Safety Agent verifies assignment through its read-only tool binding.
    return await answer_question(request.app.state.engine, request.cookies[COOKIE], ticket_id, body.question,
                                 body.previous_topic, "previous_topic" in body.model_fields_set)


class SeverityDecision(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    severity: Literal["S1", "S2", "S3", "S4"]
    reason: Literal["report_review", "rider_update", "new_evidence", "classification_correction"]
    expected_version: int = Field(ge=0)
    expected_severity: Literal["S1", "S2", "S3", "S4"] | None


@router.post("/safety/{ticket_id}/severity", dependencies=[Depends(require_same_origin)])
def set_severity(ticket_id: str, body: SeverityDecision, request: Request, db: Session = Depends(get_db)):
    actor_id = None
    try:
        with db.begin():
            db.connection().exec_driver_sql("BEGIN IMMEDIATE")
            actor = session_account(db, digest(request.cookies.get(COOKIE, "")))
            actor_id = actor.id
            safety_admin(actor)
            row = db.execute(select(SafetyQueueItem, severity_version()).join(
                Ticket, Ticket.id == SafetyQueueItem.ticket_id
            ).where(Ticket.id == ticket_id, ticket_scope(db), Ticket.deleted_at.is_(None),
                    Ticket.access_label == "safety", Ticket.assigned_to == actor.id)).one_or_none()
            if not row:
                raise HTTPException(404, "Report unavailable")
            item, version = row
            if version != body.expected_version or item.severity != body.expected_severity:
                raise HTTPException(409, "Severity changed. Refresh the ticket before reviewing it again.")
            if item.severity == body.severity:
                raise HTTPException(422, "Choose a different severity.")
            db.add(SafetySeverityChange(
                ticket_id=ticket_id, actor_id=actor.id, previous_severity=item.severity,
                severity=body.severity, reason=body.reason, occurred_at=datetime.now(timezone.utc).isoformat(),
            ))
            # Keep the original routing evidence. Only the current priority and review target change.
            item.severity = body.severity
            return {"ticket_id": ticket_id, "severity": item.severity}
    except HTTPException as error:
        if error.status_code in (401, 403, 404):
            record_access_denial(db, "safety_queue", "assigned_safety_reviewer_required", actor_id)
        raise


def review_write(ticket_id, request, db, *, claim):
    with db.begin():
        # Keep assignment and permission checks in the same write transaction.
        db.connection().exec_driver_sql("BEGIN IMMEDIATE")
        actor = safety_admin(session_account(db, digest(request.cookies.get(COOKIE, ""))))
        ticket, item = db.get(Ticket, ticket_id), db.get(SafetyQueueItem, ticket_id)
        if not ticket or ticket.deleted_at or ticket.access_label != "safety" or not item:
            raise HTTPException(404, "Report unavailable")
        at = datetime.now(timezone.utc).isoformat()
        if claim:
            owner = db.get(Account, ticket.assigned_to) if ticket.assigned_to else None
            if owner and owner.active and owner.role == Role.ADMIN and "safety_team" in permissions(owner):
                if owner.id != actor.id:
                    raise HTTPException(404, "Report unavailable")
            else:
                ticket.assigned_to = actor.id
                db.add(AuditEvent(ticket_id=ticket_id, actor_id=actor.id, event="safety_claimed", occurred_at=at))
        else:
            if ticket.assigned_to != actor.id:
                raise HTTPException(404, "Report unavailable")
            if item.human_acknowledged_at is None:
                item.human_acknowledged_at = at
                if ticket.status == "open":
                    ticket.status = "in_review"
                db.add(AuditEvent(ticket_id=ticket_id, actor_id=actor.id, event="safety_acknowledged", occurred_at=at))
        # Neither action changes the original receipt, validation time or deadline.
        return {"ticket_id": ticket_id, "assigned_to_me": True,
                "human_acknowledged_at": item.human_acknowledged_at}


@router.post("/safety/{ticket_id}/claim", dependencies=[Depends(require_same_origin)])
def claim(ticket_id: str, request: Request, db: Session = Depends(get_db)):
    return review_write(ticket_id, request, db, claim=True)


@router.post("/safety/{ticket_id}/acknowledge", dependencies=[Depends(require_same_origin)])
def acknowledge(ticket_id: str, request: Request, db: Session = Depends(get_db)):
    return review_write(ticket_id, request, db, claim=False)
