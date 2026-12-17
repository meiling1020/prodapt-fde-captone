"""Find unresolved duplicate settlements in the published payment ledger."""

from collections import defaultdict

from sqlalchemy import select
from sqlalchemy.orm import Session, aliased

from ...models import ReportOriginal, SourceEvent, StoredTrip
from ...security.privacy import rider_alias, token
from ..evidence.geography import trip_city
from .incidents import Incident
from .ingest import Payment


def reconcile(db: Session, key: bytes, incident: Incident | None = None) -> dict:
    """Run after authorisation. Only offline verification uses the whole ledger."""
    if incident and incident.service != "payments":
        raise ValueError("Payment incident required")
    zones = {group.zone for group in incident.zones} if incident else set()
    trip = aliased(SourceEvent)
    # Start from payments. A rider does not need to have opened a ticket.
    rows = db.execute(select(SourceEvent.payload, trip.payload).join_from(
        SourceEvent, trip, (trip.source == "trips") & (trip.reference == SourceEvent.trip_id)
    ).where(SourceEvent.source == "payments", SourceEvent.processed_at.is_not(None),
            trip.processed_at.is_not(None)).order_by(SourceEvent.event_time, SourceEvent.reference))

    groups = defaultdict(list)
    riders = {}
    cities = {}
    for raw, journey in rows:
        if incident:
            # Resolve city from the registered source and reuse it across the same import.
            provenance = journey["provenance"]
            if provenance not in cities:
                cities[provenance] = trip_city(db, provenance)
            if cities[provenance] != incident.city or journey["pickup_zone"] not in zones:
                continue
        event = Payment.model_validate(raw)
        riders[event.trip_id] = journey["rider_id"]
        groups[event.trip_id, event.obligation, event.currency].append(event)

    affected = []
    review = 0
    for (trip_id, _, currency), events in sorted(groups.items()):
        # A processor may send the same payment under several event IDs.
        # The first settlement time decides which window owns the charge.
        settled = {}
        corrections = defaultdict(int)
        conflict = False
        for event in events:
            if event.status == "settled":
                first = settled.setdefault(event.payment_id, event)
                if first.amount != event.amount:
                    conflict = True
            elif event.status == "correction":
                # Include credits received after the incident window.
                corrections[event.payment_id] += int(event.amount * 100)

        charges = list(settled.values())
        if len(charges) < 2:
            continue
        original = charges[0]
        extras = {charge.payment_id for charge in charges[1:]
                  if not incident or incident.start <= charge.occurred_at < incident.end}
        if not extras:
            continue
        # Split fares and unlinked credits need review before naming a rider.
        if (conflict or original.amount <= 0 or corrections.keys() - settled.keys()
                or any(c.amount != original.amount for c in charges)):
            review += 1
            continue
        cents = int(original.amount * 100)
        if any(value > cents for value in corrections.values()):
            review += 1
            continue
        # Apply each credit once, even when it reversed the original payment.
        original_credit = corrections[original.payment_id]
        outstanding = 0
        refs = []
        for charge in charges[1:]:
            remaining = cents - corrections[charge.payment_id]
            offset = min(remaining, original_credit)
            original_credit -= offset
            remaining -= offset
            if remaining and charge.payment_id in extras:
                outstanding += remaining
                refs.append(charge.payment_id)
        if outstanding:
            affected.append({
                "trip_id": trip_id, "rider": rider_alias(db, riders[trip_id]),
                "payments": [token("payment", ref, key) for ref in [original.payment_id, *refs]],
                "currency": currency, "unresolved_cents": outstanding,
            })

    # This identifies evidence for review. It never issues or proposes a refund.
    result = {"affected": affected, "rider_count": len({row["rider"] for row in affected}),
              "needs_review": review}
    if incident:
        # Include confirmed riders even when they never opened a ticket.
        potential = {riders[row["trip_id"]] for row in affected}
        reports = [ref for zone in incident.zones for ref in (*zone.tickets, *zone.reports)]
        if reports:
            potential.update(db.scalars(select(StoredTrip.rider_id).join(
                ReportOriginal, ReportOriginal.trip_id == StoredTrip.id
            ).where(ReportOriginal.ticket_id.in_(reports))))
        exposure = defaultdict(int)
        for row in affected:
            exposure[row["currency"]] += row["unresolved_cents"]
        result.update(potential_rider_count=len(potential), exposure_cents=dict(exposure))
    return result
