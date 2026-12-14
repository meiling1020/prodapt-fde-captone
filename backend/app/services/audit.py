"""Record read denials and present existing audit records in a common format."""

from datetime import datetime, timezone

from sqlalchemy import case, func, literal, select, union_all
from sqlalchemy.orm import Session

from ..models import AccessAudit, ActionAudit, ActionProposal, AuditEvent, RevealAudit, ToolAudit


def record_access_denial(db: Session, resource: str, reason: str, actor_id: str | None = None) -> None:
    # Call this at a read boundary, with no pending business writes or request-supplied references.
    db.add(AccessAudit(actor_id=actor_id, event="access_denied", resource=resource, reason=reason,
                       occurred_at=datetime.now(timezone.utc).isoformat()))
    db.commit()


def audit_feed(db: Session, limit: int) -> list[dict]:
    """Return recent safe event metadata. Each source keeps its own write path and history."""
    denial_prefix = "access_denied:"
    denied_ticket = AuditEvent.event.startswith(denial_prefix, autoescape=True)
    entries = union_all(
        select(literal("access").label("source"), AccessAudit.id, AccessAudit.occurred_at,
               AccessAudit.actor_id, AccessAudit.event, AccessAudit.resource,
               literal("denied").label("outcome"), AccessAudit.reason,
               literal(None).label("ticket_id"), literal(None).label("action_id")),
        select(literal("ticket"), AuditEvent.id, AuditEvent.occurred_at, AuditEvent.actor_id,
               case((denied_ticket, "access_denied"), else_=AuditEvent.event), literal("ticket"),
               case((denied_ticket, "denied"), else_="recorded"),
               case((denied_ticket, func.substr(AuditEvent.event, len(denial_prefix) + 1)), else_=None),
               AuditEvent.ticket_id, literal(None)),
        select(literal("tool"), ToolAudit.id, ToolAudit.occurred_at, ToolAudit.actor_id,
               ToolAudit.tool, literal("tool"), case((ToolAudit.allowed, "allowed"), else_="denied"),
               case((ToolAudit.allowed, None), else_="tool_read_unavailable"), literal(None), literal(None)),
        select(literal("action"), ActionAudit.id, ActionAudit.occurred_at, ActionAudit.actor_id,
               ActionAudit.event, literal("action"),
               case((ActionAudit.event.endswith("_denied", autoescape=True), "denied"), else_="recorded"),
               ActionAudit.reason, ActionProposal.ticket_id, ActionAudit.action_id)
        .join_from(ActionAudit, ActionProposal, ActionAudit.action_id == ActionProposal.id, isouter=True),
        select(literal("reveal"), RevealAudit.id, RevealAudit.occurred_at, RevealAudit.actor_id,
               literal("reveal"), RevealAudit.field, RevealAudit.outcome, RevealAudit.purpose,
               literal(None), literal(None)),
    ).subquery()
    rows = db.execute(select(entries).order_by(entries.c.occurred_at.desc(), entries.c.source,
                                               entries.c.id.desc()).limit(limit)).mappings()
    return [dict(row) for row in rows]
