"""Restricted event intake and replay for the local v4 workflow."""

import hashlib
import json
import logging
import re
from collections import Counter
from datetime import datetime, timezone
from typing import Literal

from pydantic import AliasChoices, Field, StrictBool, StrictInt
from sqlalchemy import insert, select
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from ...contracts import TicketRecord, Contract, Currency, Money, Text, Timestamp, Trip
from ...models import Driver, ReportOriginal, SourceEvent, StoredTrip
from ...ticket_ids import NUMBERED_TICKET_ID_PATTERN, canonical_ticket_id, source_ticket_replay_key
from ..audit import store_traces, trace_event
from ..tickets.intake import RiderReport, allocate_ticket_id, owned_report_trip, record_report
from ..tickets.triage import assess


class Alert(Contract):
    event_id: Text
    city: Text
    zone: Text
    service: Text
    error_family: Text
    occurred_at: Timestamp


class IncidentNews(Contract):
    event_id: Text = Field(pattern=r"^[0-9a-f]{64}$")
    city: Literal["Bengaluru", "NYC"]
    service: Literal["maps", "payments"]
    error_family: Literal["route_offset", "timeout_retry"]
    occurred_at: Timestamp
    sample_headline: Text | None = Field(default=None, max_length=120)


class Ticket(Contract):
    ticket_id: Text
    channel: Literal["chat", "ticket"]
    text: Text = Field(max_length=2000)
    bitext_row: StrictInt
    trip_id: Text
    city: Text
    zone: Text
    service: Text
    error_family: Text
    occurred_at: Timestamp


class Payment(Contract):
    event_id: Text
    payment_id: Text
    obligation: Text
    trip_id: Text
    currency: Currency
    amount: Money
    occurred_at: Timestamp
    status: Literal["pending", "failed", "settled", "correction"]
    refundable_cents: StrictInt | None = Field(default=None, ge=0)


class Change(Contract):
    source: Literal["rider", "dispatch"]
    occurred_at: Timestamp
    distance_metres: StrictInt = Field(gt=0)


class Trace(Contract):
    trip_id: Text
    expected: StrictInt = Field(ge=2)
    interval_seconds: StrictInt = Field(gt=0)
    planned_metres: StrictInt | None = Field(default=None, gt=0)
    planned_seconds: StrictInt | None = Field(default=None, gt=0)
    verified_change: Change | None = None


class TripLink(Contract):
    """A stream needs only these fields from a previously validated trip."""
    rider_id: Text
    pickup_time: Timestamp
    dropoff_time: Timestamp
    currency: Currency
    evidence_version: Text


class Point(Contract):
    trip_id: Text
    sequence: StrictInt = Field(ge=0)
    lat: float = Field(strict=True, ge=-90, le=90)
    lon: float = Field(strict=True, ge=-180, le=180)
    occurred_at: Timestamp


class Policy(Contract):
    policy_id: Text
    file: Text
    category: Text
    city: Text
    version: StrictInt = Field(gt=0)
    effective_from: Timestamp
    effective_to: Timestamp
    clauses: list[Text] = Field(min_length=1)
    overrides_global: StrictBool = False


class Fare(Contract):
    trip_id: Text
    policy_id: Text
    city: Text
    currency: Currency
    fixed_cents: StrictInt = Field(ge=0)
    unit_metres: StrictInt = Field(default=100, gt=0)
    rate_cents: StrictInt = Field(gt=0)
    billed_units: StrictInt = Field(gt=0)


class SafetyForm(Contract):
    ticket_id: Text = Field(validation_alias=AliasChoices("ticket_id", "case_id"))
    trip_id: Text | None = None
    description: Text = Field(max_length=2000)
    type: Literal["safety"]
    reported_at: Timestamp


class Zone(Contract):
    LocationID: Text
    Borough: str
    Zone: str
    service_zone: str


SCHEMAS = {
    "zones": (Zone, "LocationID"), "trips": (Trip, "trip_id"),
    "policies": (Policy, "policy_id"), "traces": (Trace, "trip_id"),
    "points": (Point, "trip_id"), "payments": (Payment, "event_id"),
    "alerts": (Alert, "event_id"), "tickets": (Ticket, "ticket_id"),
    "incident_news": (IncidentNews, "event_id"),
    "fares": (Fare, "trip_id"), "disputes": (TicketRecord, "ticket_id"),
    "safety": (SafetyForm, "ticket_id"),
}


def now():
    return datetime.now(timezone.utc)


def evidence(db, source, trip_id):
    """Only for restricted processors. New late points change the version on read."""
    records = db.scalars(select(SourceEvent).where(
        SourceEvent.source == source, SourceEvent.trip_id == trip_id,
        SourceEvent.processed_at.is_not(None)
    ).order_by(SourceEvent.event_time, SourceEvent.reference)).all()
    version = hashlib.sha256("".join(r.fingerprint for r in records).encode()).hexdigest()
    return version, [r.payload for r in records]


def drain(engine, size=250):
    """Publish one small group at a time. An interrupted transaction stays pending."""
    if size < 1:
        raise ValueError("invalid batch size")
    processed = 0
    while True:
        with engine.begin() as db:
            # The ledger itself is the evidence store. Publish visibility atomically.
            # Stamp the batch after taking the writer lock so it cannot predate a concurrent receipt.
            db.exec_driver_sql("BEGIN IMMEDIATE")
            at = now().isoformat()
            published = db.exec_driver_sql("""
                UPDATE restricted_source_events SET processed_at=?
                WHERE rowid IN (SELECT rowid FROM restricted_source_events
                                WHERE processed_at IS NULL ORDER BY rowid LIMIT ?)
                RETURNING trip_id
            """, (at, size)).scalars().all()
            trip_ids = {trip_id for trip_id in published if trip_id}
            ticket_ids = db.scalars(select(ReportOriginal.ticket_id)
                                    .where(ReportOriginal.trip_id.in_(trip_ids))).all() if trip_ids else []
        # Never put trace writes on the restricted intake or publication transaction.
        store_traces(engine, [trace_event("evidence_publication", "published", occurred_at=at, ticket_id=ticket_id)
                              for ticket_id in ticket_ids])
        processed += len(published)
        if len(published) < size:
            return processed


class Reject(ValueError):
    """Fixed reason codes only. Never include an untrusted field in telemetry."""


def _rider_report(source, item, ref, trip):
    # Only a trusted trip can establish identity. Unlinked reports still need triage.
    if trip:
        rider_id = trip.rider_id
    else:
        rider_id = "R-unknown-" + hashlib.sha256(ref.encode()).hexdigest()[:24]

    if source == "tickets":
        reported_at = item.occurred_at
    elif source == "safety":
        reported_at = item.reported_at
    else:
        # Disputes have no report timestamp.
        reported_at = trip.dropoff_time if trip else now()

    return RiderReport(
        rider_id=rider_id,
        trip_id=item.trip_id if trip else None,
        type="route" if source == "tickets" else item.type,
        description=item.text if source == "tickets" else item.description,
        reported_at=reported_at,
    )


# Service routing is imported, but the report and its lifecycle belong to the Workbench.
INCIDENT_CATEGORIES = {
    "maps": "route", "location": "route", "device": "route", "network": "route",
    "pricing": "fare_dispute", "fares": "fare_dispute", "payments": "payment",
}


def workbench_payload(db, item, trip):
    report = RiderReport(rider_id=trip.rider_id, trip_id=item.trip_id, type=INCIDENT_CATEGORIES[item.service],
                         description=item.text, reported_at=item.occurred_at)
    ticket_id, _, _ = record_report(
        db, report, replay_key=source_ticket_replay_key("tickets", item.ticket_id),
        validated_at=item.occurred_at, allow_sample_replay=False,
        verified_rider_trip=owned_report_trip(db, item.trip_id, trip.rider_id) is not None,
    )
    return dict(workbench_id=ticket_id, city=item.city, zone=item.zone,
                service=item.service, error_family=item.error_family, channel=item.channel)


class Importer:
    def __init__(self, engine, anchors=None, *, number_external_tickets=False):
        self.engine = engine
        self.anchors = anchors or {}
        self.number_external_tickets = number_external_tickets
        self.trips = {}
        self.policies = {}
        self.traces = {}

    def load_links(self, trip_ids):
        # Online batches may refer only to previously published development trips.
        with Session(self.engine) as db:
            rows = db.scalars(select(SourceEvent).where(
                SourceEvent.source.in_(("trips", "traces")), SourceEvent.reference.in_(trip_ids),
                SourceEvent.processed_at.is_not(None)))
            for row in rows:
                if row.source == "traces":
                    self.traces[row.reference] = Trace.model_validate(row.payload)
                else:
                    data = row.payload
                    self.trips[row.reference] = TripLink(**{k: data[k] for k in TripLink.model_fields})

    def _validation_input(self, source, raw):
        """Adapt source fields without changing the record used for replay detection."""
        if source == "trips":
            # Exact endpoints are needed by Trip validation only, never exported.
            start = self.anchors.get(raw.get("pickup_zone"))
            end = self.anchors.get(raw.get("dropoff_zone"))
            if not start or not end:
                raise Reject("unknown_zone")
            if "pickup_latlon" in raw or "dropoff_latlon" in raw:
                raise Reject("unexpected_coordinates")
            raw = dict(raw, pickup_latlon=start, dropoff_latlon=end)
        if source == "fares" and "cents_per_100m" in raw:
            # Frozen v4 expresses its rate in 100 m units. Keep the original digest.
            if "rate_cents" in raw or raw.get("unit_metres", 100) != 100:
                raise Reject("ambiguous_rate")
            raw = raw.copy()
            raw["rate_cents"] = raw.pop("cents_per_100m")
        return raw

    def validate(self, source, raw):
        schema, key = SCHEMAS[source]
        item = schema.model_validate(self._validation_input(source, raw))
        ref = getattr(item, key)
        trip_id = getattr(item, "trip_id", None)
        trip = self.trips.get(trip_id)
        report = None
        event_time = getattr(item, "occurred_at", None)
        payload = item.model_dump(mode="json", exclude_none=True)
        if source == "policies" and item.effective_from >= item.effective_to:
            raise Reject("policy_window")
        if source in ("tickets", "disputes", "safety"):
            candidate = _rider_report(source, item, ref, trip)
            event_time = candidate.reported_at
            dangerous = assess(candidate) is not None
            if dangerous or source == "disputes":
                report = candidate
                trip_id = candidate.trip_id
                payload = dict(ticket_id="TKT-"+ref if source == "tickets" else canonical_ticket_id(ref),
                               evidence_version=trip.evidence_version if trip else "v4",
                               access_label="safety" if dangerous else "support")
            if not dangerous and source == "disputes" and (
                item.type != "fare_dispute" or item.access_label != "support"
                or item.assigned_to != "OP-01" or (trip and item.evidence_version != trip.evidence_version)
            ):
                raise Reject("invalid_case")
        if source in ("tickets", "disputes", "fares", "payments", "points", "traces") and not trip:
            if not report or payload["access_label"] != "safety":
                raise Reject("unknown_trip")
        if source == "traces":
            seconds = int((trip.dropoff_time-trip.pickup_time).total_seconds())
            if item.expected != 1 + (seconds+item.interval_seconds-1)//item.interval_seconds:
                raise Reject("invalid_schedule")
        if source == "points":
            plan = self.traces.get(trip_id)
            if not plan or item.sequence >= plan.expected:
                raise Reject("unknown_sample")
            elapsed = (item.occurred_at-trip.pickup_time).total_seconds()
            if elapsed != min(item.sequence*plan.interval_seconds,
                              (trip.dropoff_time-trip.pickup_time).total_seconds()):
                raise Reject("invalid_sample_time")
            ref = f"{trip_id}/{item.sequence}"
        if source in ("payments", "fares") and item.currency != trip.currency:
            raise Reject("currency_mismatch")
        if source == "fares":
            policy = self.policies.get(item.policy_id)
            if not policy or policy.category != "fare" or policy.city != item.city or not (
                policy.effective_from <= trip.pickup_time < policy.effective_to
            ):
                raise Reject("invalid_policy")
            if item.fixed_cents + item.rate_cents*item.billed_units != trip.final_fare*100:
                raise Reject("fare_mismatch")
        # Include the original narrative in the digest, never in the queue summary.
        fingerprint = hashlib.sha256(json.dumps(raw, sort_keys=True, allow_nan=False).encode()).hexdigest()
        if source in ("disputes", "safety"):
            ref = canonical_ticket_id(ref)
        row = dict(source=source, reference=ref, fingerprint=fingerprint, trip_id=trip_id,
                   event_time=event_time.isoformat() if event_time else None, payload=payload,
                   received_at=now().isoformat(), processed_at=None)
        return row, item, report

    def stage(self, db, source, batch, counts, *, publish=False):
        """Stage a validated batch in the caller's transaction, including any reports."""
        deadline = None
        refs = [row["reference"] for row, _, _ in batch]
        seen = dict(db.execute(select(SourceEvent.reference, SourceEvent.fingerprint).where(
            SourceEvent.source == source, SourceEvent.reference.in_(refs)
        )).all())
        fresh, linked = [], {}
        for row, item, report in batch:
            ref, fingerprint = row["reference"], row["fingerprint"]
            if (self.number_external_tickets and report and source in ("disputes", "safety") and ref not in seen
                    and not re.fullmatch(NUMBERED_TICKET_ID_PATTERN, ref)):
                # Source IDs stay in the protected ledger. The workbench uses the shared number allocator.
                number = allocate_ticket_id(db, source_ticket_replay_key(source, ref))
                row = dict(row, reference=number,
                           payload=dict(row["payload"], ticket_id=number, source_reference=ref))
                ref = number
                if ref not in seen:
                    existing = db.get(SourceEvent, (source, ref))
                    if existing is not None:
                        seen[ref] = existing.fingerprint
            if ref in seen:
                if seen[ref] != fingerprint:
                    counts["rejected"] += 1
                    counts["id_conflict"] += 1
                    continue
                counts["duplicate"] += 1
            else:
                seen[ref] = fingerprint
                if report:
                    # Commit the case, receipt, audit and source ID together.
                    ticket_id = row["payload"]["ticket_id"]
                    if not re.fullmatch(NUMBERED_TICKET_ID_PATTERN, ticket_id):
                        ticket_id = allocate_ticket_id(db, source_ticket_replay_key(source, ref))
                        row = dict(row, payload=dict(row["payload"], ticket_id=ticket_id))
                    _, _, deadline = record_report(db, report, source_ticket_id=ticket_id,
                                                   validated_at=datetime.fromisoformat(row["received_at"]))
                elif source == "tickets" and item.service in INCIDENT_CATEGORIES:
                    row = dict(row, payload=workbench_payload(db, item, self.trips[item.trip_id]))
                if report or publish:
                    row["processed_at"] = now().isoformat()
                fresh.append(row)
            linked[ref] = item
        if fresh:
            db.execute(insert(SourceEvent.__table__), fresh)
            if source == "trips":
                # Store the trip and its ledger event in the same transaction. Replay still controls visibility.
                driver_ids = {row["payload"]["driver_id"] for row in fresh}
                db.execute(sqlite_insert(Driver).on_conflict_do_nothing(),
                           [{"id": driver_id} for driver_id in sorted(driver_ids)])
                fields = [column.name for column in StoredTrip.__table__.columns if column.name != "id"]
                trip_insert = sqlite_insert(StoredTrip)
                # An authorised seed can restore a missing ledger row for an existing trip.
                db.execute(trip_insert.on_conflict_do_update(
                    index_elements=[StoredTrip.id],
                    set_={field: trip_insert.excluded[field] for field in fields}),
                    [{"id": row["reference"], **{field: row["payload"][field] for field in fields}} for row in fresh])
        counts["accepted"] += len(fresh)
        return deadline, linked

    def remember(self, source, linked):
        # Rebuild links on replay too, but never link a conflicting ID.
        if source in ("trips", "policies", "traces"):
            getattr(self, source).update(linked)

    def save(self, source, batch, counts):
        if not batch:
            return
        # Serialise the ID check and insert across concurrent SQLite writers.
        with Session(self.engine) as db, db.begin():
            db.connection().exec_driver_sql("BEGIN IMMEDIATE")
            deadline, linked = self.stage(db, source, batch, counts)
        # Live batches must commit before later records can rely on them.
        self.remember(source, linked)
        if deadline and now() > deadline:
            logging.getLogger(__name__).error("Safety receipt deadline missed")

    def ingest(self, source, records):
        counts = Counter(accepted=0, duplicate=0, rejected=0)
        batch = []
        for raw in records:
            try:
                if not isinstance(raw, dict):
                    raise Reject("invalid_record")
                entry = self.validate(source, raw)
            except (ValueError, TypeError) as exc:
                counts["rejected"] += 1
                counts[str(exc) if isinstance(exc, Reject) else "invalid_record"] += 1
                continue
            if entry[2]:
                # Do not wait for ordinary records to fill or flush their batch.
                self.save(source, [entry], counts)
            else:
                batch.append(entry)
                if len(batch) == 250:
                    self.save(source, batch, counts)
                    batch = []
        self.save(source, batch, counts)
        return dict(counts)
