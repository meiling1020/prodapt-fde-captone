"""Correlate published evidence locally. No model or evaluation files are used."""

import hashlib
import json
from collections import defaultdict
from dataclasses import asdict, dataclass, field
from datetime import datetime, timedelta, timezone

from sqlalchemy import case, func, literal, or_, select
from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.orm import Session

from ...database import open_database
from ...models import IncidentRevision, ReportOriginal, ServiceZone, SourceEvent, StoredTrip, Ticket
from ..evidence.geography import registered_city
from .windows import Window, window_start
from ..audit import store_traces, trace_event

EPOCH = datetime(1970, 1, 1, tzinfo=timezone.utc)
BOUNDARY = timedelta(minutes=5)
WINDOW_MINUTES = 30

# A symptom can have several explanations. Service and signal are independent
# evidence, so an ambiguous symptom alone can leave multiple candidates tied.
RULES = {
    "payment_outage": ("payments", {"timeout_retry", "timeout"}),
    "network_timeout": ("network", {"timeout_retry", "timeout"}),
    "map_error": ("maps", {"route_offset"}),
    "gps_spoofing_ring": ("location", {"position_jump", "route_offset"}),
    "gps_sensor_error": ("device", {"position_jump"}),
    "surge_bug": ("pricing", {"multiplier_spike"}),
    "fare_rule_error": ("fares", {"tariff_mismatch", "multiplier_spike"}),
    "pricing_configuration": ("pricing", {"tariff_mismatch"}),
}


@dataclass
class ZoneGroup:
    zone: str
    alerts: list[str] = field(default_factory=list)
    tickets: list[str] = field(default_factory=list)
    linked_windows: list[str] = field(default_factory=list)
    reports: list[str] = field(default_factory=list)

    @property
    def ticket_count(self):
        return len(self.tickets) + len(self.reports)


@dataclass
class Incident:
    incident_id: str
    city: str
    service: str
    error_family: str
    start: datetime
    end: datetime
    zones: list[ZoneGroup]
    alert_count: int
    ticket_count: int
    payment_events: int
    ranked_causes: list[dict]
    uncertainty: str
    root_cause_confirmed: bool = False
    news: list[str] = field(default_factory=list)


def rank(service, family, tickets, payments, news=0):
    """Return evidence points, not probabilities or a confirmed diagnosis."""
    candidates = []
    for cause, (expected_service, signals) in RULES.items():
        if family not in signals:
            continue
        # A matching alert is required. Count each additional signal once so
        # a burst of retries cannot manufacture high confidence.
        support = ["alert_family"]
        if service == expected_service:
            support.append("service")
            if tickets:
                support.append("matching_tickets")
            if payments and service == "payments":
                support.append("payment_activity")
            if news:
                support.append("public_news_match")
        candidates.append(dict(cause=cause, score=len(support), evidence=support))
    candidates.sort(key=lambda c: (-c["score"], c["cause"]))
    if not candidates:
        return [], "unknown"
    if len(candidates) > 1 and candidates[0]["score"] == candidates[1]["score"]:
        return candidates, "tie"
    return candidates, "hypothesis"


def token(parts):
    return hashlib.sha256(json.dumps(parts, sort_keys=True).encode()).hexdigest()


def workbench_signals():
    """Project explicit support symptoms and use the linked trip for coarse geography."""
    city = registered_city(StoredTrip.provenance).correlate(StoredTrip).scalar_subquery()
    # Routed imports already have an explicit family. Do not infer a second one from their prose.
    routed = SourceEvent.payload["workbench_id"].as_string()
    routed_ids = select(routed).where(SourceEvent.source == "tickets", routed.is_not(None))
    text = func.lower(ReportOriginal.description)
    payment = (Ticket.category == "payment") & or_(
        *(text.contains(phrase) for phrase in ("timed out", "timeout", "payment outage", "payment failed",
                                               "charged twice", "double charged", "duplicate charge")))
    maps = (Ticket.category == "route") & or_(
        *(text.contains(phrase) for phrase in ("map error", "map data error", "route offset", "navigation outage")))
    return select(
        literal("reports").label("source"), Ticket.id.label("reference"),
        ReportOriginal.reported_at.label("event_time"), StoredTrip.id.label("trip_id"),
        ServiceZone.city.label("city"), ServiceZone.code.label("zone"),
        case((payment, "payments"), else_="maps").label("service"),
        case((payment, "timeout_retry"), else_="route_offset").label("family"),
    ).select_from(Ticket).join(ReportOriginal, ReportOriginal.ticket_id == Ticket.id).join(
        StoredTrip, StoredTrip.id == ReportOriginal.trip_id).join(
        ServiceZone, (ServiceZone.city == city) & (ServiceZone.code == StoredTrip.pickup_zone)
    ).where(Ticket.id.not_in(routed_ids), Ticket.access_label == "support", Ticket.deleted_at.is_(None), payment | maps)


def routed_tickets(*columns):
    """Use ledger routing only for a published, active Workbench report on the same trip."""
    payload = SourceEvent.payload
    city = registered_city(StoredTrip.provenance).correlate(StoredTrip).scalar_subquery()
    return (select(*columns).select_from(SourceEvent)
            .join(Ticket, Ticket.id == payload["workbench_id"].as_string())
            .join(ReportOriginal, ReportOriginal.ticket_id == Ticket.id)
            .outerjoin(StoredTrip, StoredTrip.id == ReportOriginal.trip_id)
            .where(SourceEvent.source == "tickets", SourceEvent.processed_at.is_not(None),
                   SourceEvent.trip_id == ReportOriginal.trip_id, payload["access_label"].as_string().is_(None),
                   Ticket.access_label == "support", Ticket.deleted_at.is_(None),
                   (StoredTrip.id.is_(None)) | (city == payload["city"].as_string())))


def signals(db):
    # Do not load narrative text, coordinates, rider identities or payment amounts.
    payload = SourceEvent.payload
    routing = (payload["city"].as_string().label("city"), payload["zone"].as_string().label("zone"),
               payload["service"].as_string().label("service"), payload["error_family"].as_string().label("family"))
    ledger = select(SourceEvent.source, SourceEvent.reference, SourceEvent.event_time, SourceEvent.trip_id,
                    *routing).where(SourceEvent.source.in_(("alerts", "payments", "incident_news")),
                                    SourceEvent.processed_at.is_not(None))
    contacts = routed_tickets(SourceEvent.source, Ticket.id, ReportOriginal.reported_at, ReportOriginal.trip_id, *routing)
    return db.execute(ledger.union_all(contacts, workbench_signals()).order_by("source", "event_time", "reference"))


def collect(db, width):
    groups = defaultdict(dict)
    payments = defaultdict(list)
    news = defaultdict(list)
    for row in signals(db):
        at = datetime.fromisoformat(row.event_time)
        # Intervals include the start and exclude the end, regardless of arrival time.
        start = EPOCH + ((at-EPOCH)//width)*width
        if row.source == "payments":
            payments[start, row.trip_id].append(row.reference)
            continue
        if row.source == "incident_news":
            news[row.city, row.service, row.family, start].append(row.reference)
            continue
        if not all((row.city, row.zone, row.service, row.family)):
            continue  # Restricted safety tickets have no ordinary routing metadata.
        key = (row.city, row.service, row.family, start, row.zone)
        if row.source == "reports" and row.service == "payments" and key not in groups:
            # A report joins one payment signature when both alert families exist.
            key = (row.city, row.service, "timeout", start, row.zone)
        # Alerts are read first. Ignore unmatched tickets without retaining
        # thousands of ordinary support enquiries in memory.
        if row.source == "alerts" or key in groups:
            groups[key][row.source, row.reference] = (at, row.trip_id)

    return groups, payments, news


def group_zones(groups, width):
    # A shared gateway failure needs both alerts and tickets in each zone.
    local = {}
    buckets = defaultdict(list)
    shared = defaultdict(list)
    for key, members in groups.items():
        city, service, family, start, zone = key
        group = ZoneGroup(zone)
        for kind, ref in members:
            getattr(group, kind).append(ref)
        local[key] = group
        if service == "payments" and family == "timeout_retry" and group.ticket_count:
            shared[city, service, family, start].append(key)
        else:
            buckets[key].append(key)

    # A matching symptom half an hour apart is weak evidence. Join only
    # payment bursts whose alert times overlap or come within five minutes.
    for candidates in shared.values():
        intervals = []
        for key in candidates:
            times = [at for (kind, _), (at, _) in groups[key].items() if kind == "alerts"]
            intervals.append((min(times), max(times), key))
        end = None
        for first, last, key in sorted(intervals):
            if end is None or first-end > BOUNDARY:
                anchor = key
                end = last
            buckets[anchor].append(key)
            end = max(end, last)

    # Link consecutive windows only within one local signature. Keep separate totals.
    for key, group in local.items():
        city, service, family, start, zone = key
        other = city, service, family, start+width, zone
        if other in local:
            last = max(at for at, _ in groups[key].values())
            first = min(at for at, _ in groups[other].values())
            if first-last <= BOUNDARY:
                group.linked_windows.append((start+width).isoformat())
                local[other].linked_windows.append(start.isoformat())

    return local, buckets


def board_incidents(items, window: Window, end: datetime, city: str | None = None):
    """Filter after correlation so boundaries never split a group."""
    start = window_start(window, end)
    return [item for item in items if item.city in ("Bengaluru", "NYC")
            and (city is None or item.city == city)
            and (start is None or start <= item.start < end)]


def correlate(db, window_minutes=WINDOW_MINUTES, *, record=True, traces: list[dict] | None = None,
              cities: set[str] | None = None):
    """Build a deterministic snapshot and stage its audit in the caller's transaction."""
    if type(window_minutes) is not int or not 1 <= window_minutes <= 1440:
        raise ValueError("Window must be 1 to 1440 whole minutes")
    width = timedelta(minutes=window_minutes)
    groups, payments, news = collect(db, width)
    local, buckets = group_zones(groups, width)
    incidents = []
    for bucket, keys in buckets.items():
        city, service, family, start, scope = bucket
        # Apply assignments before producing counts, traces or membership revisions.
        if cities is not None and city not in cities:
            continue
        zones = [local[k] for k in sorted(keys)]
        alerts = sum(len(z.alerts) for z in zones)
        tickets = sum(z.ticket_count for z in zones)
        # A payment event linked to many tickets is one observation. Settlement
        # reconciliation and identification of affected riders belong to RHC-012.
        payment_ids = set()
        if service == "payments":
            for key in keys:
                for (_, trip) in groups[key].values():
                    if trip:
                        payment_ids.update(payments.get((start, trip), ()))
        news_family = "timeout_retry" if service == "payments" and family == "timeout" else family
        articles = news.get((city, service, news_family, start), [])
        causes, uncertainty = rank(service, family, tickets, len(payment_ids), len(articles))
        # A time window and its anchor zone identify the incident.
        prefix = [city, service, family, start.isoformat(), window_minutes]
        identity = token([*prefix, scope])
        item = Incident(identity, city, service, family, start, start+width, zones,
                        alerts, tickets, len(payment_ids), causes, uncertainty, news=articles)
        incidents.append(item)
        if traces is not None:
            # Link only stored reports whose trips occur in this incident's member evidence.
            trip_ids = {trip for key in keys for _, trip in groups[key].values() if trip}
            if trip_ids:
                known_tickets = db.scalars(select(ReportOriginal.ticket_id).join(Ticket).where(
                    ReportOriginal.trip_id.in_(trip_ids), Ticket.access_label == "support", Ticket.deleted_at.is_(None)))
                traces.extend(trace_event("correlation", "matched", ticket_id=ticket_id, incident_id=identity)
                              for ticket_id in known_tickets)
        # Read-only retrieval must not create an incident revision.
        if not record:
            continue
        # Store only digests and counts. A replay leaves the audit unchanged.
        # Preserve pre-feed digests when an older incident has no new evidence.
        zone_versions = [{k: v for k, v in asdict(z).items() if k != "reports" or v} for z in zones]
        version_parts = [zone_versions, sorted(payment_ids)]
        if articles:
            version_parts.append(articles)
        version = token(version_parts)
        # A late burst can change the anchor of a merged incident. Check all
        # participating zones before classifying this revision as new.
        anchors = [token([*prefix, z.zone]) for z in zones]
        previous = db.scalar(select(IncidentRevision.version).where(
            IncidentRevision.incident_id.in_(anchors)).limit(1))
        db.execute(insert(IncidentRevision).values(
            incident_id=identity, version=version, observed_at=datetime.now(timezone.utc).isoformat(),
            event="late_update" if previous else "initial",
            alert_count=alerts, ticket_count=tickets,
        ).on_conflict_do_nothing())
    return sorted(incidents, key=lambda i: (i.start, i.incident_id))


if __name__ == "__main__":
    # A local operator can inspect aggregate results without exposing member IDs.
    engine = open_database()
    try:
        traces = []
        with Session(engine) as session, session.begin():
            results = correlate(session, traces=traces)
        store_traces(engine, traces)
        for item in results:
            summary = asdict(item)
            summary["zones"] = [dict(zone=z.zone, alerts=len(z.alerts), tickets=z.ticket_count,
                                     linked_windows=z.linked_windows) for z in item.zones]
            summary["news"] = len(item.news)
            print(json.dumps(summary, default=str))
    finally:
        engine.dispose()
