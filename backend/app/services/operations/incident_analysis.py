"""Read-only incident suggestions. Exact membership and reconciliation stay independent."""

import re
from collections import Counter
from dataclasses import dataclass
from datetime import datetime
from hashlib import sha256

from sqlalchemy import select

from ...models import ReportOriginal, SourceEvent, StoredTrip, Ticket
from .. import generation
from ..evidence import search
from ..evidence.geography import coarse_zone, registered_city
from . import ticket_clusters
from .incidents import RULES, Incident, correlate, routed_tickets

# Only controlled labels and operational words may reach the local encoder.
SYMPTOMS = {
    "connection timeout": r"\b(?:timeouts?|timed? out|time out|no response)\b",
    "repeated attempts": r"\b(?:retry|retries|retrying|tried again|try again)\b",
    "long wait": r"\b(?:taking too long|long wait|still waiting)\b",
    "transaction stalled": r"\b(?:stuck|hanging|spinning|never completed|not responding)\b",
    "duplicate charge": r"\b(?:twice|double charged|duplicate charge|charged again)\b",
    "route offset": r"\b(?:route offset|wrong route|detour|incorrect route|map error|different street|navigation outage)\b",
    "location jump": r"\b(?:position jump|gps jump|(?<!price )jumped|location changed|teleport)\b",
    "surge multiplier spike": r"\b(?:surge|multiplier|price spike|price jumped)\b",
    "tariff mismatch": r"\b(?:tariff|wrong fare|incorrect fare|fare rule|charge looks wrong)\b",
    "payment failed": r"\b(?:payment failed|declined)\b",
    "payment pending": r"\b(?:pending|not completed)\b",
    "certificate issue": r"\b(?:certificate|tls|ssl)\b",
}
PATTERNS = {label: re.compile(pattern) for label, pattern in SYMPTOMS.items()}
# Descriptions represent possible symptoms, not ground truth or labelled outcomes.
PROFILES = {
    "payment_outage": "connection timeout repeated attempts transaction stalled duplicate charge",
    "network_timeout": "connection timeout repeated attempts",
    "map_error": "route offset wrong navigation",
    "gps_spoofing_ring": "location jump route offset",
    "gps_sensor_error": "location jump device sensor",
    "surge_bug": "surge multiplier spike",
    "fare_rule_error": "tariff mismatch surge multiplier spike",
    "pricing_configuration": "tariff mismatch pricing",
}
SERVICE_TOPICS = {
    "payments": {"connection timeout", "repeated attempts", "long wait", "transaction stalled",
                 "duplicate charge", "payment pending", "payment failed"},
    "network": {"connection timeout", "repeated attempts", "certificate issue"},
    "maps": {"route offset"}, "location": {"location jump", "route offset"},
    "device": {"location jump"}, "pricing": {"surge multiplier spike", "tariff mismatch"},
    "fares": {"tariff mismatch", "surge multiplier spike"},
}


def symptoms(text):
    normal = re.sub(r"[_-]+", " ", text.lower())
    return tuple(label for label, pattern in PATTERNS.items() if pattern.search(normal))


@dataclass
class Snapshot:
    item: Incident
    history: list[Incident]
    complaints: Counter
    unmatched: Counter
    tickets: tuple[ticket_clusters.TicketSignal, ...]
    zones: dict
    matched_signals: dict[tuple[str, str], ticket_clusters.TicketSignal]


def snapshot(db, cities, incident_id, *, items=None):
    if items is None:
        items = correlate(db, record=False, cities=cities)
    item = next((i for i in items if i.incident_id == incident_id and i.city in cities), None)
    if not item:
        return None
    history = sorted((i for i in items if i.city == item.city and i.service == item.service
                      and i.end <= item.start), key=lambda i: i.start, reverse=True)[:100]
    # Restrict before projecting symptoms. Never include a ticket in a second exact group.
    occupied = {ref for other in items if other.city == item.city and other.service == item.service
                and other.start == item.start for zone in other.zones for ref in zone.tickets}
    members = {ref for zone in item.zones for ref in zone.tickets}
    zones = {z.zone: coarse_zone(db, item.city, z.zone) for z in item.zones}
    payload = SourceEvent.payload
    city = registered_city(StoredTrip.provenance).correlate(StoredTrip).scalar_subquery()
    rows = db.execute(routed_tickets(Ticket.id, ReportOriginal.reported_at, ReportOriginal.description,
                                     payload["zone"].as_string(), SourceEvent.fingerprint)
        .where(city == item.city, payload["city"].as_string() == item.city,
               payload["service"].as_string() == item.service,
               payload["zone"].as_string().in_([zone.zone for zone in item.zones]),
               payload["error_family"].as_string().is_not(None)))
    matched, unmatched = Counter(), Counter()
    tickets = []

    matched_signals = {}

    def include(zone, text, revision, exact, source, ref):
        if not text or not zones.get(zone):
            return
        labels = symptoms(text)
        if not exact and labels and not SERVICE_TOPICS.get(item.service, set()).intersection(labels):
            return
        if item.service == "payments":
            labels = tuple("payment processing is taking too long" if x == "long wait" else x for x in labels)
        signal = ticket_clusters.project(revision, zone, text, labels, exact)
        if signal:
            tickets.append(signal)
            if exact:
                matched_signals[source, ref] = signal
                matched.update(labels)
            else:
                unmatched[signal.text] += 1

    for ref, at, text, zone, revision in rows:
        if (ref in members or ref not in occupied) and item.start <= datetime.fromisoformat(at) < item.end:
            include(zone, text, revision, ref in members, "tickets", ref)
    # Only include active Support reports already linked by the alert rules.
    reports = {ref: z.zone for z in item.zones for ref in z.reports}
    if reports:
        for ref, text in db.execute(select(Ticket.id, ReportOriginal.description).join(
                ReportOriginal, Ticket.id == ReportOriginal.ticket_id).where(
                Ticket.id.in_(reports), Ticket.access_label == "support", Ticket.deleted_at.is_(None))):
            include(reports[ref], text, sha256((ref + text).encode()).hexdigest(), True, "reports", ref)
    return Snapshot(item, history, matched, unmatched, tuple(sorted(tickets, key=lambda t: t.key)), zones, matched_signals)


def retrieve(data, path, *, membership=None):
    item = data.item
    query = " ".join(dict.fromkeys((*symptoms(item.error_family), *sorted(data.complaints))))
    history = {h.incident_id: " ".join(symptoms(h.error_family)) for h in data.history}
    history = {key: text for key, text in history.items() if text}
    profiles = {cause: text for cause, text in PROFILES.items() if RULES[cause][0] == item.service}
    phrases = set(profiles.values()) | set(history.values()) | {t.text for t in data.tickets}
    scores, vectors = {}, {}
    backend = None
    mode = "rules_only"
    if query and phrases:
        mode = "bm25_only"
        if search.model_ready():
            context = query.replace("connection timeout", "payment processing timeout") if item.service == "payments" else query
            job = search.WORKER.submit(ticket_clusters.vectors, path, data, phrases, context)
            try:
                scores, vectors, backend = job.result(timeout=search.settings.vector_timeout_seconds)
                mode = "hybrid"
            except Exception:
                job.cancel()  # No library messages or complaint content in logs.

    def ranked(chunks):
        if not chunks or not query:
            return []
        lexical = search.keywords(chunks, query)
        eligible = (key for key, text in chunks.items()
                    if text in scores and scores[text] >= search.settings.threshold)
        semantic = sorted(eligible, key=lambda k: (-scores[chunks[k]], k))[:search.settings.search_candidates]
        return search.fuse(lexical, semantic)

    related = ranked(history)
    suggestions = ranked({text: text for text in data.unmatched})
    included = [t for t in data.tickets if t.exact or t.text in suggestions]
    clusters = ticket_clusters.cluster(included, vectors, scores, membership=membership)
    matches = [{"symptoms": " / ".join(g["symptoms"]) or g["summary"], "tickets": g["tickets"]}
               for g in clusters if not g["matched"]]
    alerts = [dict(zone=data.zones[z.zone], alerts=len(z.alerts), tickets=z.ticket_count)
              for z in sorted(item.zones, key=lambda z: (-len(z.alerts), z.zone))]
    prior = {h.incident_id: h for h in data.history}
    references = [{"incident_id": key, "start": prior[key].start, "symptoms": history[key],
                   "alerts": prior[key].alert_count, "tickets": prior[key].ticket_count} for key in related]
    evidence = {row["cause"]: list(row["evidence"]) for row in item.ranked_causes}
    for cause in ranked(profiles):
        evidence.setdefault(cause, []).append("symptom_similarity")
    for index, key in enumerate(related, 1):
        old = prior[key]
        if old.uncertainty == "hypothesis":
            cause = old.ranked_causes[0]["cause"]
            if cause in evidence:
                evidence[cause].append(f"history_{index}")
    return {"ticket_groups": clusters, "alert_groups": alerts,
            "retrieval": mode, "vector_backend": backend, "history": references, "suggested_groups": matches,
            "symptoms": dict(data.complaints), "evidence": evidence}


def model_facts(data, result):
    item = data.item
    zones = {g["zone"]: i for i, g in enumerate(result["alert_groups"][:12], 1)}
    groups = [g for g in result["ticket_groups"] if g["zone"] in zones]
    return generation.IncidentFacts(
        rule_cause=item.ranked_causes[0]["cause"] if item.uncertainty == "hypothesis" else "uncertain",
        signal=item.error_family if any(item.error_family in signals for _, signals in RULES.values()) else "unknown",
        service=item.service if item.service in {r[0] for r in RULES.values()} else "other",
        candidates=tuple(generation.IncidentCandidate(
            cause=cause, signals=tuple(signals)) for cause, signals in result["evidence"].items()),
        alerts=item.alert_count, tickets=item.ticket_count, payment_events=item.payment_events,
        related_groups=len(result["suggested_groups"]),
        zone_alert_counts=tuple(g["alerts"] for g in result["alert_groups"][:12]),
        clusters=tuple(generation.IncidentCluster(
            zone=zones[g["zone"]],
            matched=g["matched"], tickets=g["tickets"], symptoms=tuple(g["symptoms"]))
            for g in groups[:12]),
    )
