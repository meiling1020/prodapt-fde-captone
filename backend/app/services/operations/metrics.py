"""Optional local Prometheus snapshots. Only fixed labels and numeric aggregates leave SQLite."""
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from math import ceil, isfinite
from pathlib import Path
from tempfile import NamedTemporaryFile

from sqlalchemy import distinct, func, select
from sqlalchemy.orm import Session, aliased

from ...models import (
    AccessAudit, ActionAudit, ActionProposal, IncidentRevision, SafetyQueueItem, SafetySeverityChange,
    SourceEvent, Ticket, TraceEvent,
)
from ...settings import CAPSTONE_DIR
from ..audit import REPORTING_CITIES, audit_metrics, city_metrics
from ..tickets.triage import REVIEW_SECONDS, ROUTING_SECONDS, deadline_for
from .incidents import board_incidents, correlate
from .windows import WINDOWS, Window

HOME = CAPSTONE_DIR / ".runtime/monitoring"


def collect_metrics(db: Session, end: datetime, windows: tuple[Window, ...], *, service_wide: bool = True):
    totals = Counter()

    def add(name, value, **labels):
        if value is None:
            return
        number = float(value)
        if isfinite(number):
            totals[name, tuple(labels.items())] += number

    audit = audit_metrics(db) if service_wide else None
    incidents = correlate(db, record=False)
    for window in windows:
        rows = audit["cities"] if audit and window == "all" else city_metrics(db, window, end)
        counts = Counter(item.city for item in board_incidents(incidents, window, end))
        for city in REPORTING_CITIES:
            add("board_incidents", counts[city], city=city, window=window)
        for city in (*REPORTING_CITIES, "Unknown"):
            add("window_contacts", 0, city=city, window=window)
            add("window_refunded", 0, city=city, window=window)
        for row in rows:
            city = row["city"]
            add("window_contacts", row["contacts"], city=city, window=window)
            add("window_refunded", row["refunded_tickets"], city=city, window=window)

    if not audit:
        return totals

    for row in audit["cities"]:
        city = row["city"]
        add("contacts", row["contacts"], city=city)
        add("refunded_tickets", row["refunded_tickets"], city=city)
    add("incidents_observed", db.scalar(select(func.count(distinct(IncidentRevision.incident_id)))))
    add("resolution_mean_ms", audit["mean_first_resolution_ms"])
    add("routing_mean_ms", audit["mean_safety_receipt_ms"])
    if latest := audit["pipeline"]["last_published_at"]:
        add("last_published_seconds", datetime.fromisoformat(latest).timestamp())
    add("pending_events", audit["pipeline"]["pending"])
    add("oldest_pending_seconds", audit["pipeline"]["oldest_pending_seconds"] or 0)
    add("gps_published", db.scalar(select(func.count()).select_from(SourceEvent).where(
        SourceEvent.source == "points", SourceEvent.processed_at.is_not(None))))
    attempts = db.scalar(select(func.count()).where(TraceEvent.stage == "event_ingestion"))
    add("ingestion_attempts", attempts)
    add("ingestion_errors", audit["pipeline"]["storage_errors"])

    for row in audit["models"]:
        provider = row["provider"] if row["provider"] in {"local_slm", "openai", "rules_only"} else "other"
        outcome = row["outcome"] if row["outcome"] in {
            "accepted", "unavailable", "rejected", "budget_blocked", "fallback"
        } else "other"
        add("model_results", row["count"], provider=provider, outcome=outcome)
        add("model_attempts", row["count"], provider=provider)
        add("model_tokens", row["tokens"], provider=provider)
        add("model_cost_usd", row["estimated_cost_usd"], provider=provider)
        if row["outcome"] in {"unavailable", "rejected", "budget_blocked", "fallback"}:
            add("model_exceptions", row["count"], outcome=row["outcome"])

    recent = (end - timedelta(hours=24)).isoformat()
    snapshot_at = end.isoformat()
    model_cost = db.scalar(select(func.sum(TraceEvent.cost_microusd)).where(
        TraceEvent.stage == "model", TraceEvent.occurred_at >= recent, TraceEvent.occurred_at < snapshot_at,
    ))
    if model_cost is not None:
        add("model_cost_24h_usd", model_cost / 1_000_000)
    add("api_access_denials_24h", db.scalar(select(func.count(AccessAudit.id)).where(
        AccessAudit.event == "access_denied", AccessAudit.occurred_at >= recent, AccessAudit.occurred_at < snapshot_at,
    )))
    add("refund_approvals_24h", db.scalar(
        select(func.count(distinct(ActionAudit.action_id)))
        .join(ActionProposal, ActionProposal.id == ActionAudit.action_id)
        .where(ActionProposal.action_type == "refund", ActionAudit.event == "approved",
               ActionAudit.occurred_at >= recent, ActionAudit.occurred_at < snapshot_at)
    ))
    approvals = dict(db.execute(select(ActionProposal.action_type, func.count(ActionProposal.id))
                                .join(Ticket, Ticket.id == ActionProposal.ticket_id)
                                .where(ActionProposal.status == "proposed", Ticket.deleted_at.is_(None))
                                .group_by(ActionProposal.action_type)).all())
    for action in ("refund", "deactivate_driver"):
        add("pending_approvals", approvals.get(action, 0), action=action)

    for stage in ("support_chat", "dispute_analysis"):
        durations = db.scalars(select(TraceEvent.duration_ms).where(
            TraceEvent.stage == stage, TraceEvent.duration_ms.is_not(None)
        ).order_by(TraceEvent.id.desc()).limit(500)).all()
        if durations:
            durations.sort()
            for quantile in (0.5, 0.95):
                add("latency_ms", durations[ceil(len(durations) * quantile) - 1], stage=stage, quantile=quantile)

    add_safety_metrics(db, end, add)
    add("snapshot_timestamp_seconds", end.timestamp())
    return totals


def snapshot(db: Session) -> str:
    totals = collect_metrics(db, datetime.now(timezone.utc), WINDOWS)
    lines = []
    for (name, labels), value in sorted(totals.items()):
        suffix = ",".join(f'{key}="{label}"' for key, label in labels)
        key = name + ("{" + suffix + "}" if suffix else "")
        lines.append(f"ridedesk_{key} {value}\n")
    return "".join(lines)


def management_sources(db: Session, window: Window, end: datetime) -> dict:
    """Reconcile the dashboard with the same calculation on the app database."""
    region = db.info.get("region")
    totals = collect_metrics(db, end, (window,), service_wide=not region)

    def value(name, **labels):
        return totals.get((name, tuple(labels.items())))

    cities = []
    for city in (region,) if region else (*REPORTING_CITIES, "Unknown"):
        contacts = value("window_contacts", city=city, window=window)
        refunded = value("window_refunded", city=city, window=window)
        cities.append({
            "city": city, "contacts": contacts, "refunded_tickets": refunded,
            "refund_rate": refunded / contacts if contacts else None,
            "incidents": value("board_incidents", city=city, window=window),
        })
    service = None if region else {
        "s1_awaiting_ack": value("safety_s1_awaiting_ack"),
        "s1_late_24h": value("s1_routing_24h", status="late"),
        "s1_unverified_24h": value("s1_routing_24h", status="unverified"),
        "overdue_reviews": sum(value("safety_review", severity=level, status="overdue") for level in REVIEW_SECONDS),
        "awaiting_classification": value("safety_awaiting_classification"),
        "mean_first_verified_ms": value("resolution_mean_ms"),
        "pending_approvals": sum(value("pending_approvals", action=action)
                                 for action in ("refund", "deactivate_driver")),
        "refund_approvals_24h": value("refund_approvals_24h"),
        "api_access_denials_24h": value("api_access_denials_24h"),
        "pending_events": value("pending_events"),
        "oldest_pending_seconds": value("oldest_pending_seconds"),
        "storage_errors": value("ingestion_errors"),
        "model_cost_24h_usd": value("model_cost_24h_usd"),
    }
    return {"observed_at": end.isoformat(), "cities": cities, "service": service}


def add_safety_metrics(db: Session, end: datetime, add):
    routing_states = ("met", "late")
    review_states = ("acknowledged_on_time", "acknowledged_late", "pending", "overdue")
    for level in ROUTING_SECONDS:
        add("safety_sla_target_seconds", ROUTING_SECONDS[level], severity=level, stage="routing")
        for state in routing_states:
            add("safety_routing", 0, severity=level, status=state)
    add("safety_routing", 0, severity="S1", status="unverified")
    for state in (*routing_states, "unverified"):
        add("s1_routing_24h", 0, status=state)
    for level in REVIEW_SECONDS:
        add("safety_sla_target_seconds", REVIEW_SECONDS[level], severity=level, stage="acknowledgement")
        for state in review_states:
            add("safety_review", 0, severity=level, status=state)
    for name in ("safety_restricted_at_intake", "safety_awaiting_classification", "safety_s1_awaiting_ack"):
        add(name, 0)

    breaches = pending = 0
    delays = []
    samples = defaultdict(list)
    oldest_wait = dict.fromkeys((*ROUTING_SECONDS, "unknown"), 0)
    recent = end - timedelta(hours=24)

    def observe(stage, level, milestone, seconds):
        if recent <= milestone <= end and seconds >= 0:
            samples[stage, level].append(seconds)

    # Read the first revision to preserve intake severity, including an originally blank level.
    first_change = select(SafetySeverityChange.id).where(
        SafetySeverityChange.ticket_id == SafetyQueueItem.ticket_id
    ).order_by(SafetySeverityChange.id).limit(1).scalar_subquery()
    first_commit = select(TraceEvent.id).where(
        TraceEvent.ticket_id == SafetyQueueItem.ticket_id, TraceEvent.stage == "s1_durable_routing"
    ).order_by(TraceEvent.id).limit(1).scalar_subquery()
    change = aliased(SafetySeverityChange)
    commit = aliased(TraceEvent)
    rows = db.execute(select(
            SafetyQueueItem.severity, SafetyQueueItem.validated_at, SafetyQueueItem.queue_received_at,
            SafetyQueueItem.human_acknowledged_at,
            func.coalesce(change.previous_severity, "unknown").label("previous_severity"),
            change.occurred_at.label("classified_at"),
            SafetyQueueItem.queue_deadline, SafetyQueueItem.reason == "advisory_review",
            Ticket.deleted_at.is_not(None), commit.outcome, commit.duration_ms, commit.occurred_at,
    ).join(Ticket, Ticket.id == SafetyQueueItem.ticket_id)
     .outerjoin(change, change.id == first_change)
     .outerjoin(commit, commit.id == first_commit))
    for (level, start, receipt, ack, previous_severity, classified_at, route_by, advisory,
         deleted, commit_result, commit_ms, committed_at) in rows:
        intake_level = previous_severity if classified_at else level or "unknown"
        validated = datetime.fromisoformat(start)
        received = datetime.fromisoformat(receipt)
        acknowledged = datetime.fromisoformat(ack) if ack else None
        receipt_seconds = (received - validated).total_seconds()
        if intake_level in ROUTING_SECONDS:
            # Older fixtures may omit the deadline. Real intake persists it.
            deadline = datetime.fromisoformat(route_by) if route_by else deadline_for(validated, intake_level)
            state = "late" if received > deadline else "met"
            if intake_level == "S1":
                if commit_result == "late":
                    state = "late"
                elif state == "met" and commit_result != "met":
                    state = "unverified"
                breaches += state == "late"
                observed_at = datetime.fromisoformat(committed_at) if committed_at else received
                if recent <= observed_at < end:
                    add("s1_routing_24h", 1, status=state)
                observe("queue_receipt", intake_level, received, receipt_seconds)
                if committed_at and commit_ms is not None:
                    observe("routing", intake_level, datetime.fromisoformat(committed_at), commit_ms / 1000)
            else:
                observe("routing", intake_level, received, receipt_seconds)
            add("safety_routing", 1, severity=intake_level, status=state)
        elif not advisory:
            add("safety_restricted_at_intake", 1)
            observe("routing", "unknown", received, receipt_seconds)

        if acknowledged:
            delays.append((acknowledged - received).total_seconds())
        else:
            pending += 1

        if deleted:
            continue
        add("safety_reports", 1, severity=level if level in ROUTING_SECONDS else "unknown")
        if intake_level == "unknown" and classified_at:
            classified = datetime.fromisoformat(classified_at)
            observe("classification", "unknown", classified, (classified - validated).total_seconds())
        if level in ROUTING_SECONDS and acknowledged:
            observe("acknowledgement", level, acknowledged, (acknowledged - validated).total_seconds())
        if level is None or (level in ROUTING_SECONDS and not acknowledged):
            wait_level = level or "unknown"
            oldest_wait[wait_level] = max(oldest_wait[wait_level], (end - validated).total_seconds())
        if level in REVIEW_SECONDS:
            target = deadline_for(validated, level, review=True)
            if acknowledged:
                state = "acknowledged_late" if acknowledged > target else "acknowledged_on_time"
            else:
                state = "overdue" if end > target else "pending"
            add("safety_review", 1, severity=level, status=state)
        elif level == "S1" and not acknowledged:
            add("safety_s1_awaiting_ack", 1)
        elif level is None:
            add("safety_awaiting_classification", 1)

    add("s1_late_receipts", breaches)
    add("awaiting_ack", pending)
    if delays:
        add("ack_mean_seconds", sum(delays) / len(delays))
    for level, seconds in oldest_wait.items():
        add("safety_oldest_wait_seconds", seconds, severity=level)
    for (stage, level), seconds in samples.items():
        seconds.sort()
        for statistic, index in (("p50", ceil(len(seconds) / 2) - 1),
                                 ("p95", ceil(len(seconds) * 0.95) - 1), ("max", -1)):
            add("safety_latency_seconds", seconds[index], stage=stage, severity=level, statistic=statistic)


def publish(engine, folder: Path):
    with Session(engine) as db:
        db.connection().exec_driver_sql("BEGIN")
        data = snapshot(db)
    with NamedTemporaryFile(mode="w", dir=folder, delete=False) as output:
        output.write(data)
    path = Path(output.name)
    path.chmod(0o644)
    path.replace(folder / "metrics")
