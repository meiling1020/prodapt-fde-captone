"""Check aggregate-only output against the protected Audit API."""
import secrets
from datetime import datetime, timedelta, timezone
from itertools import count

import pytest
from sqlalchemy.orm import Session

from app.database import open_database
from app.models import AccessAudit, Account, ActionAudit, ActionProposal, Refund, SafetyQueueItem, SafetySeverityChange, Ticket, TraceEvent
from app.services.audit import audit_metrics, city_metrics
from app.services.operations.metrics import management_sources, publish, snapshot


def test_metrics_and_fixed_dimensions(tmp_path):
    engine = open_database(tmp_path / "monitor.sqlite3")
    at = "2026-12-16T10:00:00+00:00"
    with Session(engine) as db, db.begin():
        for i, second in enumerate(("00", "01")):
            ref = f"PRIVATE-{i}"
            db.add(Ticket(id=ref, category="safety", access_label="safety", created_at=at))
            db.flush()
            db.add(SafetyQueueItem(ticket_id=ref, severity="S1", reason="PRIVATE",
                                   validated_at=at, queue_received_at=f"2026-12-16T10:01:{second}+00:00",
                                   human_acknowledged_at=None if i else "2026-12-16T10:01:12+00:00"))
        db.add(TraceEvent(stage="model", provider='PRIVATE"\\n', outcome="PRIVATE",
                          occurred_at=at, tokens=20, cost_microusd=125000))
    with Session(engine) as db:
        metrics = audit_metrics(db)
        data = snapshot(db)
    assert metrics["cities"][0]["contacts"] == 2
    assert 'ridedesk_contacts{city="Unknown"} 2.0' in data
    assert "ridedesk_s1_late_receipts 1.0" in data
    assert "ridedesk_awaiting_ack 1.0" in data
    assert "ridedesk_ack_mean_seconds 12.0" in data
    assert 'ridedesk_model_cost_usd{provider="other"} 0.125' in data
    assert "PRIVATE" not in data and "ticket_id" not in data
    engine.dispose()


def test_empty_snapshot_has_no_invented_cost_or_latency(tmp_path):
    engine = open_database(tmp_path / "empty.sqlite3")
    folder = tmp_path / "public"
    folder.mkdir()
    publish(engine, folder)
    publish(engine, folder)
    assert list(folder.iterdir()) == [folder / "metrics"]
    text = (folder / "metrics").read_text()
    assert "model_cost" not in text and "latency_ms" not in text
    assert "safety_latency_seconds" not in text
    assert "ridedesk_pending_events 0.0" in text
    assert 'ridedesk_safety_routing{severity="S1",status="unverified"} 0.0\n' in text
    assert 'ridedesk_safety_review{severity="S4",status="overdue"} 0.0\n' in text
    assert "ridedesk_model_cost_24h_usd" not in text
    assert 'ridedesk_s1_routing_24h{status="late"} 0.0\n' in text
    engine.dispose()


def test_safety_routing_review_and_classification_snapshot(tmp_path):
    engine = open_database(tmp_path / "deadlines.sqlite3")
    recent = datetime.now(timezone.utc) - timedelta(minutes=1)
    old = recent - timedelta(days=2)
    with Session(engine) as db, db.begin():
        db.add(Account(id="PRIVATE", role="admin", password_hash=secrets.token_hex(32), grants=["safety_team"]))
        db.flush()
        references = count()

        def queue(level, start, *, receipt=0, deadline=None, ack=None, change=None,
                  advisory=False, deleted=False, commit=None, commit_seconds=None):
            ref = f"PRIVATE-{next(references)}"

            def at(seconds):
                return (start + timedelta(seconds=seconds)).isoformat()

            db.add(Ticket(id=ref, category="safety", access_label="safety", created_at=at(0),
                          deleted_at=at(0) if deleted else None))
            db.flush()
            db.add(SafetyQueueItem(ticket_id=ref, severity=change or level,
                                   reason="advisory_review" if advisory else "PRIVATE", validated_at=at(0),
                                   queue_received_at=at(receipt), queue_deadline=at(deadline) if deadline else None,
                                   human_acknowledged_at=at(ack) if ack is not None else None))
            db.flush()
            if change:
                db.add(SafetySeverityChange(ticket_id=ref, actor_id="PRIVATE", previous_severity=level,
                                            severity=change, reason="PRIVATE", occurred_at=at(600)))
            if commit:
                db.add(TraceEvent(ticket_id=ref, stage="s1_durable_routing", outcome=commit,
                                  occurred_at=at(commit_seconds), duration_ms=round(commit_seconds * 1000)))

        measured = recent - timedelta(hours=5)
        queue("S1", measured, receipt=0.5, commit="met", commit_seconds=0.6)
        queue("S1", measured, receipt=58, commit="late", commit_seconds=61, change="S3", ack=14401)
        queue("S1", old, receipt=30)
        queue("S1", measured, receipt=0.5, ack=30)
        queue("S2", old, receipt=300, deadline=300, ack=900)
        queue("S2", recent, receipt=1)
        queue("S3", measured, receipt=901, ack=14400)
        queue("S3", old, receipt=1, deleted=True)
        queue("S4", old, receipt=900)
        queue("S4", old, receipt=901, change="S1")
        queue(None, old, ack=30)
        queue(None, recent - timedelta(minutes=15), change="S4")
        queue(None, old, advisory=True)
        queue(None, old, deleted=True)

    with Session(engine) as db:
        data = snapshot(db)
    for severity, state, expected in (
        ("S1", "met", 1), ("S1", "late", 1), ("S1", "unverified", 2),
        ("S2", "met", 2), ("S2", "late", 0),
        ("S3", "met", 1), ("S3", "late", 1),
        ("S4", "met", 1), ("S4", "late", 1),
    ):
        assert f'ridedesk_safety_routing{{severity="{severity}",status="{state}"}} {expected}.0\n' in data
    for severity, state, expected in (
        ("S2", "acknowledged_on_time", 1), ("S2", "pending", 1), ("S2", "overdue", 0),
        ("S3", "acknowledged_on_time", 1), ("S3", "acknowledged_late", 1), ("S3", "overdue", 0),
        ("S4", "overdue", 1), ("S4", "pending", 1),
    ):
        assert f'ridedesk_safety_review{{severity="{severity}",status="{state}"}} {expected}.0\n' in data
    assert "ridedesk_s1_late_receipts 1.0\n" in data
    assert 'ridedesk_s1_routing_24h{status="late"} 1.0\n' in data
    assert 'ridedesk_s1_routing_24h{status="met"} 1.0\n' in data
    assert 'ridedesk_s1_routing_24h{status="unverified"} 1.0\n' in data
    assert "ridedesk_safety_s1_awaiting_ack 3.0\n" in data
    assert "ridedesk_safety_restricted_at_intake 3.0\n" in data
    assert "ridedesk_safety_awaiting_classification 2.0\n" in data
    for stage, severity, statistic, seconds in (
        ("routing", "S1", "p50", 0.6), ("routing", "S1", "p95", 61), ("routing", "S1", "max", 61),
        ("queue_receipt", "S1", "p50", 0.5), ("queue_receipt", "S1", "p95", 58),
        ("routing", "S2", "p95", 1), ("routing", "S3", "p95", 901), ("routing", "unknown", "p95", 0),
        ("acknowledgement", "S3", "p50", 14400), ("acknowledgement", "S3", "p95", 14401),
        ("classification", "unknown", "p95", 600),
    ):
        assert f'ridedesk_safety_latency_seconds{{stage="{stage}",severity="{severity}",statistic="{statistic}"}} {float(seconds)}\n' in data
    assert 'stage="acknowledgement",severity="S2",statistic=' not in data
    assert 'ridedesk_safety_sla_target_seconds{severity="S1",stage="routing"} 60.0\n' in data
    assert 'ridedesk_safety_sla_target_seconds{severity="S3",stage="acknowledgement"} 14400.0\n' in data
    assert 'ridedesk_safety_oldest_wait_seconds{severity="S3"} 0.0\n' in data
    assert 'ridedesk_safety_sla_target_seconds{severity="S1",stage="acknowledgement"}' not in data
    assert "PRIVATE" not in data and "ticket_id" not in data
    engine.dispose()


def test_management_aggregates_are_recent_and_approval_counts_are_pending(tmp_path):
    engine = open_database(tmp_path / "management.sqlite3")
    now = datetime.now(timezone.utc)
    with Session(engine) as db, db.begin():
        db.add(Account(id="PRIVATE", role="admin", password_hash=secrets.token_hex(32)))
        db.add(Ticket(id="PRIVATE-ACTIVE", category="payment", access_label="support"))
        db.add(Ticket(id="PRIVATE-DELETED", category="payment", access_label="support", deleted_at=now.isoformat()))
        db.flush()
        for i, (action, status, ref) in enumerate((
            ("refund", "proposed", "PRIVATE-ACTIVE"), ("deactivate_driver", "proposed", "PRIVATE-ACTIVE"),
            ("refund", "verified", "PRIVATE-ACTIVE"), ("refund", "proposed", "PRIVATE-DELETED"),
            ("refund", "reversed", "PRIVATE-ACTIVE"), ("refund", "approved", "PRIVATE-ACTIVE"),
            ("deactivate_driver", "approved", "PRIVATE-ACTIVE"), ("refund", "rejected", "PRIVATE-ACTIVE"),
            ("refund", "approved", "PRIVATE-ACTIVE"),
        )):
            db.add(ActionProposal(id=f"PRIVATE-{i}", ticket_id=ref, action_type=action, status=status,
                                  requested_by="PRIVATE", version=str(i), snapshot={}, created_at=now.isoformat()))
        db.flush()
        for index, event, age in (
            (2, "approved", 10), (2, "approved", 9), (2, "verified", 8),
            (4, "approved", 20), (4, "reversed", 5), (5, "approved", 4),
            (6, "approved", 3), (7, "rejected", 2), (8, "approved", 1500),
        ):
            db.add(ActionAudit(action_id=f"PRIVATE-{index}", event=event, reason="PRIVATE",
                              occurred_at=(now - timedelta(minutes=age)).isoformat()))
        for offset in (timedelta(minutes=2), timedelta(days=2), timedelta(days=-1)):
            at = (now - offset).isoformat()
            db.add(AccessAudit(event="access_denied", actor_id="PRIVATE", resource="PRIVATE", reason="PRIVATE",
                               occurred_at=at))
            db.add(TraceEvent(stage="model", provider="openai", outcome="accepted",
                              occurred_at=at, cost_microusd=24000))
    with Session(engine) as db:
        data = snapshot(db)
        sources = management_sources(db, "24h", now)
    assert "ridedesk_api_access_denials_24h 1.0\n" in data
    assert "ridedesk_model_cost_24h_usd 0.024\n" in data
    assert "ridedesk_refund_approvals_24h 3.0\n" in data
    assert sources["service"]["refund_approvals_24h"] == 3
    assert 'ridedesk_pending_approvals{action="refund"} 1.0\n' in data
    assert 'ridedesk_pending_approvals{action="deactivate_driver"} 1.0\n' in data
    assert "PRIVATE" not in data
    engine.dispose()


def test_demo_safety_mix_is_repeatable_and_exported(tmp_path, seed_database):
    import re

    from sqlalchemy import func, select
    from app.models import AuditEvent, SafetyAdvisory, SafetyQueueItem
    from scripts.demo.seed_safety_mix import migrate_demo_ticket, seed_safety_mix

    engine = open_database(tmp_path / "safety-mix.sqlite3")
    try:
        seed_database(engine)
        expected = {"S1": 5, "S2": 9, "S3": 34, "S4": 26, "unknown": 6}
        assert seed_safety_mix(engine) == expected
        # Simulate a database seeded before the numeric format was enforced.
        legacy = "TKT-DEMO-SAFETY-001"
        with Session(engine) as db, db.begin():
            first = db.scalar(select(AuditEvent.ticket_id).where(
                AuditEvent.event == "safety_demo_mix_seeded").order_by(AuditEvent.id))
            migrate_demo_ticket(db, first, legacy)
        assert seed_safety_mix(engine) == {}
        with Session(engine) as db:
            assert db.get(SafetyQueueItem, first) is not None
            assert db.get(SafetyQueueItem, legacy) is None
        assert seed_safety_mix(engine) == {}
        with Session(engine) as db:
            ids = db.scalars(select(AuditEvent.ticket_id).where(
                AuditEvent.event == "safety_demo_mix_seeded")).all()
            assert len(set(ids)) == 80
            assert all(re.fullmatch(r"TKT-[0-9]{3,5}", ref) for ref in ids)
            assert db.scalar(select(func.count()).select_from(SafetyAdvisory).where(
                SafetyAdvisory.ticket_id.in_(ids))) == 0
            data = snapshot(db)
        for severity, count in expected.items():
            assert f'ridedesk_safety_reports{{severity="{severity}"}} {count}.0\n' in data
        assert "ridedesk_s1_late_receipts 0.0" in data
        assert "DEMO-SAFETY" not in data
    finally:
        engine.dispose()


def test_city_window_includes_start_excludes_end_and_undated(tmp_path):
    engine = open_database(tmp_path / "windows.sqlite3")
    end = datetime(2026, 12, 16, 10, tzinfo=timezone.utc)
    with Session(engine) as db, db.begin():
        for i, at in enumerate((end - timedelta(hours=1), end, end - timedelta(days=2), None)):
            db.add(Ticket(id=f"PRIVATE-{i}", category="safety", access_label="safety",
                          created_at=at.isoformat() if at else None))
        db.flush()
        assert [city_metrics(db, w, end)[0]["contacts"] for w in ("1h", "24h", "7d", "all")] == [1, 1, 2, 4]
    engine.dispose()


@pytest.mark.anyio
async def test_audit_window_matches_export_and_honours_reversals(access, sign_in):
    client, engine, _ = access
    now = datetime.now(timezone.utc).isoformat()
    with Session(engine) as db, db.begin():
        db.get(Account, "ADM-01").grants = ["audit"]
        db.add(Ticket(id="PRIVATE", category="payment", access_label="support", created_at=now))
        db.flush()
        for i in range(2):
            db.add(ActionProposal(id=str(i), ticket_id="PRIVATE", action_type="refund", requested_by="OP-01",
                                  version=str(i), snapshot={}, status="verified", created_at=now))
            db.flush()
            db.add(Refund(id=str(i), action_id=str(i), payment_id=str(i), trip_id="T-101",
                          amount_cents=1, currency="INR", occurred_at=now))
    await sign_in()
    assert (await client.get("/audit?include_metrics=false")).status_code == 403
    assert (await client.get("/audit/metric-sources")).status_code == 403
    await sign_in("ADM-01")
    assert (await client.get("/audit?window=bad")).status_code == 422
    trace = (await client.get("/audit?include_metrics=false&ticket_id=TKT-101")).json()
    assert trace["ticket_id"] == "TKT-101" and "metrics" not in trace
    with Session(engine) as db:
        from sqlalchemy import func, select
        from app.models import StoredTrip
        assert db.get(StoredTrip, "T-101").provenance == "fixture:local"
        rows = city_metrics(db, "all", datetime.now(timezone.utc))
        assert {r["city"] for r in rows} == {"Unknown"}
        assert rows[0]["contacts"] == db.scalar(select(func.count(Ticket.id)))
        assert 'city="Demo"' not in snapshot(db)
    for remaining in (2, 1, 0):
        with Session(engine) as db, db.begin():
            if remaining < 2:
                db.get(Refund, str(remaining)).reversed_at = now
                db.flush()
            data = snapshot(db)
        rows = (await client.get("/audit?window=1h")).json()["metrics"]["cities"]
        row = next(r for r in rows if r["city"] == "Unknown")
        assert row["refunded_tickets"] == int(remaining > 0)
        assert row["refund_rate"] == int(remaining > 0) / row["contacts"]
        assert f'ridedesk_window_contacts{{city="Unknown",window="1h"}} {row["contacts"]}.0' in data
        assert f'ridedesk_window_refunded{{city="Unknown",window="1h"}} {row["refunded_tickets"]}.0' in data
        assert "PRIVATE" not in data
        response = await client.get("/audit/metric-sources?window=1h")
        assert response.status_code == 200 and response.headers["cache-control"] == "no-store"
        result = response.json()
        source = next(city for city in result["cities"] if city["city"] == "Unknown")
        assert source == row | {"incidents": None}
        denials = result["service"]["api_access_denials_24h"]
        assert f"ridedesk_api_access_denials_24h {denials}\n" in data
        assert "PRIVATE" not in response.text

    regional = await client.get("/audit/metric-sources?window=1h", headers={"X-RideDesk-Region": "Unknown"})
    assert regional.json()["cities"] == [source] and regional.json()["service"] is None
    events = (await client.get("/audit?source=access&event=access_denied&include_metrics=false")).json()["items"]
    assert len(events) == denials and all(event["source"] == "access" for event in events)


@pytest.mark.anyio
async def test_city_contacts_include_published_ledger_once(access):
    from app.models import SourceEvent
    from scripts.datasets.operations_data import START
    from scripts.demo.seed_incidents import seed_incidents

    _, engine, _ = access
    with Session(engine) as db:
        before = sum(row["contacts"] for row in city_metrics(db, "all", START))
    seed_incidents(engine)
    seed_incidents(engine)
    with Session(engine) as db, db.begin():
        def counts(window="all", end=START):
            return {r["city"]: r["contacts"] for r in city_metrics(db, window, end)}

        assert counts() == {"Bengaluru": 2880, "Unknown": before}
        assert 'ridedesk_window_contacts{city="Bengaluru",window="all"} 2880.0' in snapshot(db)
        assert counts("1h", START + timedelta(minutes=30))["Bengaluru"] == 2400
        assert counts("1h", START)["Bengaluru"] == 120
        db.get(SourceEvent, ("tickets", "demo-payments-A-ticket-0")).processed_at = None
        db.get(SourceEvent, ("tickets", "demo-payments-A-ticket-1")).payload = {"access_label": "safety"}
        db.add(SourceEvent(source="disputes", reference="TKT-9998", fingerprint="test",
                           payload={"source_reference": "demo-payments-A-ticket-2"},
                           received_at=START.isoformat(), processed_at=START.isoformat()))
        db.add(Ticket(id="TKT-9998", category="fare_dispute", access_label="support"))
        db.flush()
        # The canonical queue owns these contacts even when a replay marker changes.
        assert counts() == {"Bengaluru": 2880, "Unknown": before + 1}
