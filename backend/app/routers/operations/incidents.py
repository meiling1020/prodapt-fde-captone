"""Event intake and protected incident reads for the Support workbench."""

import os
import secrets
from datetime import datetime, timezone
from time import monotonic
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import case, func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from ...database import get_db
from ...models import ActionProposal, Ticket, TicketAssignmentAudit, Account, ReportOriginal, Role, ServiceZone, SourceEvent
from ...settings import PaymentSettings
from ...security.access import COOKIE, INCIDENT_GRANTS, current_account, digest, permissions, session_account
from ...services import chat_intent, generation
from ...services.evidence.search import index_path
from ...services.operations import incident_analysis, incident_chat, incident_grouping
from ..auth import require_same_origin
from ...services.audit import record_access_denial, store_traces, trace_event
from ...services.evidence.geography import coarse_zone
from ...services.operations.incident_brief import evidence_rows
from ...services.operations.incident_ticket_metadata import member_metadata, member_query
from ...services.operations.incidents import RULES, board_incidents, correlate, token
from ...services.operations.windows import Window, window_start
from ...services.operations.ingest import Importer, drain
from ...services.operations.payments import reconcile

router = APIRouter()


SERVICES = {service for service, _ in RULES.values()}
SIGNALS = {signal for _, signals in RULES.values() for signal in signals}


def public_service(item):
    return item.service if item.service in SERVICES else "other"


def incident_summary(db, item):
    groups = [{"zone": coarse_zone(db, item.city, group.zone),
               "alerts": len(group.alerts), "tickets": group.ticket_count}
              for group in item.zones]
    return {
        "incident_id": item.incident_id, "city": item.city, "service": public_service(item),
        "start": item.start, "end": item.end, "zones": [g["zone"] for g in groups if g["zone"]],
        "zone_totals": groups, "signal": item.error_family if item.error_family in SIGNALS else None,
        "alert_count": item.alert_count, "ticket_count": item.ticket_count, "news_count": len(item.news),
        "payment_events": item.payment_events, "ranked_causes": item.ranked_causes,
        "uncertainty": item.uncertainty,
    }


class Batch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: Literal["v4"]
    source: Literal["points", "alerts", "payments"]
    records: list[dict] = Field(min_length=1, max_length=250)


@router.post("/events")
def receive(batch: Batch, request: Request):
    # Streaming needs its own configured ingestion secret. Human sessions cannot submit batches.
    token = os.environ.get("COPILOT_INGEST_TOKEN", "")
    supplied = request.headers.get("authorization", "")
    if len(token) < 32 or not secrets.compare_digest(supplied.encode(), f"Bearer {token}".encode()):
        raise HTTPException(401, "Ingestion identity required")
    importer = Importer(request.app.state.engine)
    started = monotonic()
    try:
        if batch.source != "alerts":
            importer.load_links({r["trip_id"] for r in batch.records if isinstance(r.get("trip_id"), str)})
        counts = importer.ingest(batch.source, batch.records)
        drain(importer.engine)
        store_traces(importer.engine, [trace_event("event_ingestion", "rejected_records" if counts["rejected"] else "processed",
                                                   duration_ms=round((monotonic() - started) * 1000))])
        return counts
    except SQLAlchemyError:
        store_traces(importer.engine, [trace_event("event_ingestion", "error", duration_ms=round((monotonic() - started) * 1000))])
        raise HTTPException(503, "Storage unavailable. Replay the batch.") from None


def incident_cities(account: Account = Depends(current_account), db: Session = Depends(get_db)):
    grants = permissions(account)
    cities = set()
    if account.role == Role.SUPPORT and "support" in grants:
        cities = set(INCIDENT_GRANTS)
    elif account.role == Role.ADMIN:
        cities = {city for city, grant in INCIDENT_GRANTS.items() if grant in grants}
    if cities:
        region = db.info.get("region")
        return cities & {region} if region else cities
    record_access_denial(db, "incidents", "permission_required", account.id)
    raise HTTPException(403, "Access denied")


@router.get("/incidents")
def incident_list(city: Literal["Bengaluru", "NYC"] | None = None, window: Window = "all",
                  service: str | None = Query(None, max_length=32),
                  zone: str | None = Query(None, max_length=32),
                  offset: int = Query(0, ge=0), cities: set[str] = Depends(incident_cities),
                  db: Session = Depends(get_db)):
    # Correlation includes member references internally. Project aggregates explicitly.
    traces = []
    incidents = board_incidents(reversed(correlate(db, record=False, traces=traces, cities=cities)),
                                window, datetime.now(timezone.utc), city)
    store_traces(db.get_bind(), traces)
    items = []
    for item in incidents:
        if service and service != public_service(item):
            continue
        summary = incident_summary(db, item)
        if not zone or zone in summary["zones"]:
            items.append(summary)
    return {"total": len(items), "has_more": len(items) > offset + 50, "items": items[offset:offset + 50]}


def signal_query(cities, source, window, service, zone, end, *, include_city_news=False):
    payload = SourceEvent.payload
    city = payload["city"].as_string()
    stored_service = payload["service"].as_string()
    public_service_name = case((stored_service.in_(sorted(SERVICES)), stored_service), else_="other")
    zone_code = ServiceZone.code
    source_names = {"alerts": "alerts", "news": "incident_news"}
    sources = tuple(source_names.values()) if source == "all" else (source_names[source],)
    query = select(
        SourceEvent.source, SourceEvent.reference, SourceEvent.event_time, city.label("city"),
        public_service_name.label("service"), zone_code.label("zone"), payload["error_family"].as_string().label("family"),
        payload["sample_headline"].as_string().label("sample_headline"),
    ).outerjoin(ServiceZone, (SourceEvent.source == "alerts") & (ServiceZone.city == city)
                & (zone_code == payload["zone"].as_string())).where(
        SourceEvent.source.in_(sources), city.in_(cities), SourceEvent.processed_at.is_not(None),
        SourceEvent.event_time.is_not(None),
    )
    if start := window_start(window, end):
        query = query.where(SourceEvent.event_time >= start.isoformat(), SourceEvent.event_time < end.isoformat())
    if service:
        query = query.where(public_service_name == service)
    if zone:
        zone_match = zone_code == zone
        if include_city_news:
            zone_match |= SourceEvent.source == "incident_news"
        query = query.where(zone_match)
    return query


@router.get("/incidents/feed")
def incident_feed(source: Literal["all", "alerts", "news"] = "all", window: Window = "all",
                  service: str | None = Query(None, max_length=32),
                  zone: str | None = Query(None, max_length=32),
                  offset: int = Query(0, ge=0), cities: set[str] = Depends(incident_cities),
                  db: Session = Depends(get_db)):
    """Return individual published signals, including news without a linked incident."""
    query = signal_query(cities, source, window, service, zone, datetime.now(timezone.utc))
    total = db.scalar(select(func.count()).select_from(query.subquery()))
    rows = db.execute(query.order_by(SourceEvent.event_time.desc(), SourceEvent.source, SourceEvent.reference)
                      .offset(offset).limit(50)).all()

    links = {(row.source, row.reference): [] for row in rows}
    summaries = {}
    if links:
        traces = []
        for incident in correlate(db, record=False, cities=cities, traces=traces):
            members = {("alerts", ref) for group in incident.zones for ref in group.alerts}
            members.update(("incident_news", ref) for ref in incident.news)
            if matching := links.keys() & members:
                summaries[incident.incident_id] = incident_summary(db, incident)
                for member in matching:
                    links[member].append(incident.incident_id)
        store_traces(db.get_bind(), [trace for trace in traces if trace["incident_id"] in summaries])
    items = [{
        "source": "news" if row.source == "incident_news" else "alerts",
        "city": row.city, "service": row.service, "at": row.event_time, "zone": row.zone,
        "signal": row.family if row.family in SIGNALS else None,
        "sample_headline": row.sample_headline if row.source == "incident_news" else None,
        "incident_ids": links[row.source, row.reference],
    } for row in rows]
    return {"total": total, "has_more": total > offset + 50, "items": items, "incidents": summaries}


class GroupingScope(BaseModel):
    model_config = ConfigDict(extra="forbid")
    window: Window = "all"
    service: str | None = Field(default=None, max_length=32)
    zone: str | None = Field(default=None, max_length=32)


def grouping_snapshot(engine, token, region, scope, end):
    with Session(engine, info={"region": region}) as db:
        cities = incident_cities(session_account(db, token), db)
        query = signal_query(cities, "all", scope.window, scope.service, scope.zone, end, include_city_news=True)
        return incident_grouping.snapshot(db, query, cities)


@router.post("/incidents/group", dependencies=[Depends(require_same_origin)])
async def group_incidents(scope: GroupingScope, request: Request):
    engine = request.app.state.engine
    args = (engine, digest(request.cookies.get(COOKIE, "")), request.state.region, scope, datetime.now(timezone.utc))
    snapshot = await run_in_threadpool(grouping_snapshot, *args)
    if snapshot is None:
        return {"model": "insufficient", "groups": []}
    facts, display = snapshot
    guidance = await generation.generator.group_incidents(facts, monotonic() + generation.INCIDENT_TOTAL_SECONDS)
    await run_in_threadpool(store_traces, engine, [
        trace_event("model", attempt.outcome, provider=attempt.provider, duration_ms=attempt.duration_ms,
                    tokens=attempt.tokens, cost_microusd=attempt.cost_microusd)
        for attempt in guidance.attempts
    ])
    if snapshot != await run_in_threadpool(grouping_snapshot, *args):
        raise HTTPException(409, "Signals changed. Refresh and try again.")
    return {"model": guidance.mode, "groups": [[display[ref - 1] for ref in group] for group in guidance.groups]}


@router.get("/incidents/{incident_id}/members")
def incident_members(incident_id: str, source: Literal["alerts", "tickets", "news"],
                     offset: int = Query(0, ge=0), cities: set[str] = Depends(incident_cities),
                     db: Session = Depends(get_db)):
    """Resolve membership server-side. Never expose submitted references or narratives."""
    item = next((i for i in correlate(db, record=False, cities=cities)
                 if i.incident_id == incident_id), None)
    if not item:
        raise HTTPException(404, "Record unavailable")
    zones, events = member_events(db, item, source)
    page = db.execute(events.offset(offset).limit(20))
    return {"total": len(zones), "items": [
        {"zone": zones[kind, ref], "at": at} for kind, ref, at in page
    ]}


def member_events(db, item, source):
    zones = {}
    if source == "news":
        zones.update({("incident_news", ref): None for ref in item.news})
    else:
        for group in item.zones:
            zone = coarse_zone(db, item.city, group.zone)
            zones.update({(source, ref): zone for ref in getattr(group, source)})
            if source == "tickets":
                zones.update({("reports", ref): zone for ref in group.reports})
    if source == "tickets":
        ids = [ref for kind, ref in zones if kind == "tickets"]
        events = select(case((ReportOriginal.ticket_id.in_(ids), "tickets"), else_="reports").label("source"),
                        ReportOriginal.ticket_id.label("reference"), ReportOriginal.reported_at.label("event_time")
                        ).where(ReportOriginal.ticket_id.in_([ref for _, ref in zones]))
        return zones, events.order_by("event_time", "source", "reference")
    ledger_source = "incident_news" if source == "news" else source
    events = select(SourceEvent.source, SourceEvent.reference, SourceEvent.event_time).where(
        SourceEvent.source == ledger_source,
        SourceEvent.reference.in_([ref for kind, ref in zones if kind == ledger_source]),
        SourceEvent.processed_at.is_not(None)
    )
    return zones, events.order_by("event_time", "source", "reference")


@router.get("/incidents/{incident_id}/payments")
def incident_payments(incident_id: str, cities: set[str] = Depends(incident_cities),
                      db: Session = Depends(get_db)):
    key = PaymentSettings().token_key.get_secret_value().encode()
    if len(key) < 32:
        raise HTTPException(503, "Payment evidence unavailable")
    # The caller cannot widen the incident window or select arbitrary trips.
    traces = []
    incident = next((item for item in correlate(db, traces=traces, cities=cities)
                     if item.incident_id == incident_id and item.service == "payments"), None)
    if not incident:
        raise HTTPException(404, "Record unavailable")
    result = reconcile(db, key, incident)
    db.commit()  # Keep the same opaque rider alias on the next authorised read.
    store_traces(db.get_bind(), traces)
    return result


def analysis_snapshot(engine, token, region, incident_id):
    with Session(engine, info={"region": region}) as db:
        cities = incident_cities(session_account(db, token), db)
        data = incident_analysis.snapshot(db, cities, incident_id)
        if not data:
            raise HTTPException(404, "Record unavailable")
        return data


@router.post("/incidents/{incident_id}/ticket-groups", dependencies=[Depends(require_same_origin)])
def grouped_tickets(incident_id: str, request: Request):
    """Resolve authorised display metadata after clustering, without invoking generation."""
    engine = request.app.state.engine
    token = digest(request.cookies.get(COOKIE, ""))
    region = request.state.region
    data = analysis_snapshot(engine, token, region, incident_id)
    membership = {}
    result = incident_analysis.retrieve(data, index_path(engine.url.database), membership=membership)
    groups = [g for g in result["ticket_groups"] if g["matched"]]
    ungrouped = {}
    with Session(engine, info={"region": region}) as db:
        actor = session_account(db, token)
        cities = incident_cities(actor, db)
        current = incident_analysis.snapshot(db, cities, incident_id)
        if current is None:
            raise HTTPException(404, "Record unavailable")
        if data != current:
            raise HTTPException(409, "Incident changed. Refresh the board.")
        metadata = member_metadata(db, current.item, actor)
        zones, events = member_events(db, current.item, "tickets")
        for sequence, (kind, ref, at) in enumerate(db.execute(events), 1):
            zone = zones[kind, ref]
            signal = current.matched_signals.get((kind, ref))
            group = membership.get((zone, signal.text)) if signal else None
            if group is None:
                group = ungrouped.setdefault(zone, {"zone": zone, "symptoms": [], "summary": "Unclassified"})
            group.setdefault("members", []).append({
                "sequence": sequence, "at": at, **metadata.get(ref, {"ticket_id": None, "name": None}),
            })
    return {"groups": groups + list(ungrouped.values()), "retrieval": result["retrieval"]}


@router.post("/incidents/{incident_id}/analysis", dependencies=[Depends(require_same_origin)])
async def analyse_incident(incident_id: str, request: Request):
    engine = request.app.state.engine
    args = (engine, digest(request.cookies.get(COOKIE, "")), request.state.region, incident_id)
    data = await run_in_threadpool(analysis_snapshot, *args)
    result = await run_in_threadpool(incident_analysis.retrieve, data, index_path(engine.url.database))
    guidance = generation.Guidance()
    if result["evidence"]:
        if data != await run_in_threadpool(analysis_snapshot, *args):
            raise HTTPException(409, "Incident changed. Refresh the board.")
        facts = incident_analysis.model_facts(data, result)
        guidance = await generation.generator.incident(facts, monotonic() + generation.INCIDENT_TOTAL_SECONDS)
    traces = [trace_event("incident_retrieval", result["retrieval"], incident_id=incident_id)]
    traces.extend(trace_event("model", a.outcome, incident_id=incident_id, provider=a.provider,
                              duration_ms=a.duration_ms, tokens=a.tokens, cost_microusd=a.cost_microusd)
                  for a in guidance.attempts)
    await run_in_threadpool(store_traces, engine, traces)
    if data != await run_in_threadpool(analysis_snapshot, *args):
        raise HTTPException(409, "Incident changed. Refresh the board.")
    # A model can highlight an evidenced candidate or abstain. Never replace the rule ranking.
    selected = guidance.note if guidance.note in result["evidence"] else None
    if guidance.mode == "rules_only" and data.item.uncertainty == "hypothesis":
        selected = data.item.ranked_causes[0]["cause"]
    brief = None
    if guidance.brief:
        row = evidence_rows(facts)[guidance.brief.focus - 1]
        brief = {"analysis": guidance.brief.analysis, "recommendation": guidance.brief.recommendation,
                 "evidence": {**row, "zone": result["alert_groups"][row["zone"] - 1]["zone"]}}
    return {**result, "incident_id": incident_id, "hypothesis": selected, "model": guidance.mode, "brief": brief}


class IncidentAssignment(BaseModel):
    model_config = ConfigDict(extra="forbid")
    confirm_version: str | None = Field(default=None, pattern="^[0-9a-f]{64}$")


@router.post("/incidents/{incident_id}/assign-to-me", dependencies=[Depends(require_same_origin)])
def assign_incident(incident_id: str, body: IncidentAssignment, request: Request, db: Session = Depends(get_db)):
    return transfer_incident(incident_id, body, request, db)


@router.post("/incidents/{incident_id}/assign/{assignee}", dependencies=[Depends(require_same_origin)])
def assign_incident_to_support(incident_id: str, assignee: str, body: IncidentAssignment,
                               request: Request, db: Session = Depends(get_db)):
    return transfer_incident(incident_id, body, request, db, assignee)


def transfer_incident(incident_id, body, request, db, assignee=None):
    """Preview by default. Rebuild the exact Workbench selection under the write lock on confirmation."""
    session_key = digest(request.cookies.get(COOKIE, ""))
    actor_id = None
    try:
        with db.begin():
            if body.confirm_version:
                db.connection().exec_driver_sql("BEGIN IMMEDIATE")
            actor = session_account(db, session_key)
            actor_id = actor.id
            grants = permissions(actor)
            if actor.role != Role.ADMIN or "support" not in grants or not grants.intersection(INCIDENT_GRANTS.values()):
                raise HTTPException(403, "Access denied")
            cities = incident_cities(actor, db)
            item = next((i for i in correlate(db, record=False, cities=cities)
                         if i.incident_id == incident_id), None)
            if not item:
                raise HTTPException(404, "Record unavailable")
            tickets = db.scalars(member_query(db, item, actor).order_by(Ticket.id)).all()
            if len(tickets) != item.ticket_count:
                raise HTTPException(409, "Ticket scope changed")
            recipient = actor_id
            if assignee is not None:
                reviewer = db.get(Account, assignee)
                if not reviewer or reviewer.role != Role.SUPPORT or "support" not in permissions(reviewer):
                    raise HTTPException(422, "Support agent unavailable")
                recipient = reviewer.id
            changes = [t for t in tickets if t.assigned_to != recipient]
            blocked = db.scalar(select(func.count(func.distinct(ActionProposal.ticket_id))).where(
                ActionProposal.ticket_id.in_([t.id for t in changes]),
                ActionProposal.status.in_(("proposed", "approved")),
            ))
            version = token([session_key, actor_id, recipient, incident_id, [(t.id, t.assigned_to) for t in tickets]])
            if not body.confirm_version:
                return {"matched": len(tickets), "changes": len(changes), "blocked": blocked,
                        "version": version if changes and not blocked else None}
            if blocked or not changes or not secrets.compare_digest(version, body.confirm_version):
                raise HTTPException(409, "Preview the assignment again")
            now = datetime.now(timezone.utc).isoformat()
            for ticket in changes:
                db.add(TicketAssignmentAudit(ticket_id=ticket.id, actor_id=actor_id,
                                             previous_assignee=ticket.assigned_to, assignee=recipient, occurred_at=now))
                ticket.assigned_to = recipient
            return {"assigned": len(changes)}
    except HTTPException as error:
        if error.status_code in (401, 403, 404):
            record_access_denial(db, "ticket_assignment", "assignment_scope_required", actor_id)
        raise


def chat_snapshot(engine, session_key, region, incident_id):
    with Session(engine, info={"region": region}) as db:
        cities = incident_cities(session_account(db, session_key), db)
        item = next((i for i in correlate(db, record=False, cities=cities) if i.incident_id == incident_id), None)
        if not item:
            raise HTTPException(404, "Record unavailable")
        return incident_summary(db, item)


@router.post("/incidents/{incident_id}/chat", dependencies=[Depends(require_same_origin)])
async def incident_conversation(incident_id: str, body: incident_chat.Question, request: Request):
    return await answer_incident(incident_id, body, request)


async def answer_incident(incident_id, body, request, selected=None):
    engine = request.app.state.engine
    args = (engine, digest(request.cookies.get(COOKIE, "")), request.state.region, incident_id)
    summary = await run_in_threadpool(chat_snapshot, *args)
    phrase = chat_intent.normalize(body.question)
    if chat_intent.denial(phrase):
        return {"answer": "I can discuss this incident using aggregate evidence only.", "model": "restricted"}
    words = tuple(w for w in phrase.split() if w in incident_chat.VOCAB)[:64]
    terms = set(words)
    # A request can only open the existing preview. The model cannot invoke it.
    if selected == "preview" or (selected is None and terms & {"assign", "take", "handle", "put", "give", "ownership"}
            and terms & {"me", "my", "mine", "i"} and terms & {"tickets", "these", "them", "ownership"}
            and not terms & {"no", "not", "why", "should", "which", "who", "how"}
            and "n't" not in phrase and "never" not in phrase):
        return {"preview": True}
    if not words:
        return {"answer": incident_chat.evidence(summary, "clarify"), "model": "rules_only"}
    facts = incident_chat.Facts(words=words, previous_topic=body.previous_topic, service=summary["service"],
                                signal=summary["signal"] or "unknown", alerts=summary["alert_count"],
                                tickets=summary["ticket_count"], zones=len(summary["zone_totals"]),
                                news=summary["news_count"])
    guidance = await generation.generator.incident_question(facts, monotonic() + generation.settings.generation_timeout_seconds)
    if guidance.attempts:
        await run_in_threadpool(store_traces, engine, [
            trace_event("model", a.outcome, incident_id=incident_id, provider=a.provider,
                        duration_ms=a.duration_ms, tokens=a.tokens, cost_microusd=a.cost_microusd)
            for a in guidance.attempts])
    if summary != await run_in_threadpool(chat_snapshot, *args):
        raise HTTPException(409, "Incident changed. Refresh the board.")
    topic, answer = guidance.conversation or (incident_chat.fallback(words, body.previous_topic), "")
    if topic == "ownership":
        answer = "An authorised Admin can request an assignment preview for these tickets."
    return {"answer": (answer + " " + incident_chat.evidence(summary, topic, request.state.region)).strip(),
            "topic": topic, "model": guidance.mode}
