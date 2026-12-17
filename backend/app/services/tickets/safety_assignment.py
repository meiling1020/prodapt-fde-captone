"""Choose a reviewer inside the same transaction as restricted routing."""

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ...models import Account, Role, Ticket
from ...security.access import permissions


def safety_reviewer(db: Session, linked_ticket_id: str | None = None) -> Account | None:
    admins = db.scalars(select(Account).where(Account.active.is_(True), Account.role == Role.ADMIN))
    eligible = {admin.id: admin for admin in admins if "safety_team" in permissions(admin)}
    if not eligible:
        return None
    # Keep verified follow-ups together while the original owner remains eligible.
    if linked_ticket_id:
        prior = db.get(Ticket, linked_ticket_id)
        if prior and prior.assigned_to in eligible:
            return eligible[prior.assigned_to]
    if len(eligible) == 1:
        return next(iter(eligible.values()))
    counts = dict(db.execute(
        select(Ticket.assigned_to, func.count()).where(
            Ticket.access_label == "safety", Ticket.deleted_at.is_(None),
            Ticket.status.in_(("open", "in_review")), Ticket.assigned_to.in_(eligible.keys()),
        ).group_by(Ticket.assigned_to)
    ).all())
    return min(eligible.values(), key=lambda admin: (counts.get(admin.id, 0), admin.id))
