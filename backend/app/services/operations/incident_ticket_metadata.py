"""Only return ticket metadata already available in the current user's Workbench."""

from sqlalchemy import select

from ...models import ReportOriginal, Role, Ticket
from ...security.access import permissions
from ...security.regions import ticket_scope


def member_query(db, item, actor):
    refs = [ref for zone in item.zones for ref in (*zone.tickets, *zone.reports)]
    query = select(Ticket).join(ReportOriginal).where(
        Ticket.id.in_(refs), ticket_scope(db), Ticket.access_label == "support", Ticket.deleted_at.is_(None))
    if actor.role != Role.ADMIN:
        query = query.where(Ticket.assigned_to == actor.id)
    return query


def member_metadata(db, item, actor):
    if "support" not in permissions(actor):
        return {}
    query = member_query(db, item, actor)
    return {ticket.id: {"ticket_id": ticket.id, "name": ticket.title, "status": ticket.status,
                        "assigned_to": ticket.assigned_to}
            for ticket in db.scalars(query)}
