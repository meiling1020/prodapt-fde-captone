"""Build small, privacy-safe signal batches for incident grouping suggestions."""

from collections import defaultdict
from datetime import datetime, timedelta, timezone

from sqlalchemy import Integer, cast, func, select

from ..generation import GroupSignal, IncidentGroupingFacts, group_options
from .incidents import RULES, WINDOW_MINUTES, correlate

MAX_BATCHES = 12
WINDOW_SECONDS = WINDOW_MINUTES * 60
SERVICES = {service for service, _ in RULES.values()}
SYMPTOMS = {symptom for _, symptoms in RULES.values() for symptom in symptoms}


def snapshot(db, signals, cities):
    events = signals.subquery()
    seconds = cast(func.strftime("%s", events.c.event_time), Integer)
    bucket = (seconds - seconds % WINDOW_SECONDS).label("bucket")
    batches = db.execute(select(
        events.c.city, events.c.service, events.c.family, events.c.source, events.c.zone,
        bucket, func.count().label("count"), func.min(seconds).label("first_at"), func.max(seconds).label("last_at"),
    ).where(events.c.service.in_(sorted(SERVICES)), events.c.family.in_(sorted(SYMPTOMS)),
            (events.c.source == "incident_news") | events.c.zone.is_not(None))
        .group_by(events.c.city, events.c.service, events.c.family, events.c.source, events.c.zone, bucket)
        .order_by(bucket.desc(), events.c.city, events.c.service, events.c.family, events.c.source, events.c.zone)
        .limit(120)).all()

    candidates = defaultdict(list)
    for batch in batches:
        symptom = "timeout_retry" if batch.service == "payments" and batch.family == "timeout" else batch.family
        candidates[batch.city, batch.service, symptom, batch.bucket].append(batch)

    tickets = {}
    if any(len(rows) >= 2 for rows in candidates.values()):
        for item in correlate(db, record=False, cities=cities):
            for zone in item.zones:
                tickets[item.city, item.service, item.error_family, int(item.start.timestamp()), zone.zone] = zone.ticket_count

    facts, display = [], []
    windows, zones = {}, {}
    for (city, service, symptom, epoch), rows in candidates.items():
        # A model batch should only contain plausible candidates. Keep both sources available.
        has_alerts = any(row.source == "alerts" for row in rows)
        has_news = any(row.source == "incident_news" for row in rows)
        if not has_alerts or len(rows) < 2 or (service != "payments" and not has_news):
            continue
        remaining = MAX_BATCHES - len(facts)
        if remaining < 2:
            break
        start = datetime.fromtimestamp(epoch, timezone.utc)
        # If a signature is large, keep the city-wide news batch and bound the local batches.
        for row in sorted(rows, key=lambda row: row.source != "incident_news")[:remaining]:
            source = "news" if row.source == "incident_news" else "alerts"
            count = tickets.get((city, service, row.family, epoch, row.zone), 0) if source == "alerts" else 0
            facts.append(GroupSignal(
                id=len(facts) + 1, city=1 if city == "Bengaluru" else 2,
                zone=zones.setdefault((city, row.zone), len(zones)+1) if row.zone is not None else None,
                window=windows.setdefault(epoch, len(windows)+1), service=service, symptom=symptom,
                source=source, count=row.count, tickets=count,
                first_minute=(row.first_at - epoch) // 60, last_minute=(row.last_at - epoch) // 60,
            ))
            display.append({
                "city": city, "service": service, "start": start, "end": start + timedelta(seconds=WINDOW_SECONDS),
                "zone": row.zone, "source": source, "count": row.count, "signal": row.family, "tickets": count,
            })
    if not group_options(facts):
        return None
    return IncidentGroupingFacts(signals=tuple(facts)), display
