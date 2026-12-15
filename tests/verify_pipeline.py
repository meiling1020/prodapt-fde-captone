"""Explicit offline replay using the frozen v4 development split in a temporary DB."""

import json
from unittest.mock import patch
import secrets
from collections import Counter
from datetime import timedelta
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database import open_database
from app.models import AuditEvent, Ticket, IncidentRevision, RiderAlias, SafetyQueueItem, SourceEvent
from app.services.operations.incidents import correlate
from app.services.operations.payments import reconcile
from app.ticket_ids import canonical_ticket_id
from scripts.ingest_data import NYC_EXPORT, import_v4


def development_cases():
    # Use the frozen input manifest of disputes, never a naming convention or answer file.
    return {canonical_ticket_id(json.loads(line)["case_id"]) for line in (NYC_EXPORT / "development/disputes.jsonl").read_text().splitlines()}


@pytest.fixture(scope="module")
def pipeline(tmp_path_factory, seed_database):
    # Both checks use one development import. Only the replay check imports again.
    engine = open_database(tmp_path_factory.mktemp("pipeline") / "v4.sqlite3")
    try:
        seed_database(engine)
        first = import_v4(engine)
        assert all(not counts["rejected"] for counts in first["sources"].values())
        yield engine, first
    finally:
        engine.dispose()


def test_v4_import_and_replay(pipeline):
    engine, first = pipeline
    print(first)
    with Session(engine) as db:
        totals = dict(db.execute(select(SourceEvent.source, func.count()).group_by(SourceEvent.source)).all())
        queue = Counter(db.scalars(select(SafetyQueueItem.severity)))
        audits = db.scalar(select(func.count()).select_from(AuditEvent))
        assert db.scalar(select(func.count()).select_from(SourceEvent).where(SourceEvent.processed_at.is_(None))) == 0
        assert not db.scalar(select(Ticket.id).where(Ticket.access_label == "support", Ticket.id.like("TKT-S-%")))
        print("queue", queue, "audits", audits)
    engine.dispose()
    replay = import_v4(engine)
    print(replay)
    assert replay["published"] == 0
    # The local seed and the frozen import coexist. Score only the imported disputes.
    seeded = Counter(trips=1, traces=1, points=97, policies=1, fares=1, payments=2, disputes=1)
    imported = Counter({k: v["accepted"] for k, v in first["sources"].items()})
    assert totals == imported + seeded
    assert imported == dict(zones=265, trips=40003, safety=200, policies=20, traces=2000,
                          points=35838, alerts=600, tickets=20000, payments=16, fares=10, disputes=10)
    # Frozen follow-ups lack a verified prior case link, so they stay in restricted review.
    assert queue == {None: 50, "S1": 50, "S2": 50, "S3": 50}
    assert first["published"] == sum(imported.values()) - 210
    for source, result in first["sources"].items():
        assert result["rejected"] == 0
        assert result["duplicate"] == int(source == "payments")
        assert replay["sources"][source] == dict(accepted=0, rejected=0,
                                                duplicate=result["accepted"]+result["duplicate"])
    with Session(engine) as db:
        for item in db.scalars(select(SafetyQueueItem)):
            assert item.human_acknowledged_at is None
            assert db.get(Ticket, item.ticket_id).access_label == "safety"
            if item.severity == "S1":
                assert item.validated_at <= item.queue_received_at <= item.queue_deadline
        policy = db.get(SourceEvent, ("policies", "NYC-fare-v2")).payload
        assert any("earlier corrections" in line for line in policy["clauses"])
        assert db.scalar(select(func.count()).select_from(AuditEvent)) == audits
        assert Counter(db.scalars(select(SafetyQueueItem.severity))) == queue
        assert db.scalar(select(func.count()).select_from(SourceEvent)) == sum(totals.values())


def test_development_incidents(pipeline):
    engine, _ = pipeline
    with Session(engine) as db, db.begin():
        items = correlate(db)
    with Session(engine) as db, db.begin():
        assert correlate(db) == items
        assert len(db.scalars(select(IncidentRevision)).all()) == 5

    # Score predictions by exact membership, independent of their ordering.
    labels = (NYC_EXPORT / "evaluation/incidents.jsonl").read_text().splitlines()
    expected = {frozenset(r["alert_ids"]): r["cause"] for r in map(json.loads, labels)}
    assert len(items) == len(expected) == 5
    seen = set()
    for item in items:
        members = [ref for z in item.zones for ref in z.alerts]
        tickets = [ref for z in item.zones for ref in z.tickets]
        assert seen.isdisjoint(members+tickets)
        seen.update(members+tickets)
        assert len(set(members)) == item.alert_count == 120
        assert len(set(tickets)) == item.ticket_count == (2400 if item.city == "Bengaluru" else 100)
        assert item.ranked_causes[0]["cause"] == expected[frozenset(members)]
        assert item.uncertainty == "hypothesis" and not item.root_cause_confirmed
        print(item.service, item.ranked_causes[0]["cause"], item.alert_count, item.ticket_count)

    outage, = [i for i in items if i.city == "Bengaluru"]
    assert outage.start.astimezone(ZoneInfo("Asia/Kolkata")).strftime("%H:%M") == "18:00"
    assert outage.end-outage.start == timedelta(minutes=30)
    assert [(z.zone, len(z.alerts), len(z.tickets)) for z in outage.zones] == [
        ("A", 70, 1400), ("B", 50, 1000)]
    assert outage.payment_events == 5


def test_full_payment_ledger(pipeline):
    engine, first = pipeline
    assert first["sources"]["payments"] == dict(accepted=16, duplicate=1, rejected=0)
    key = secrets.token_bytes(32)
    with Session(engine) as db, db.begin():
        # Freeze both predictions before opening the offline answer file.
        full = reconcile(db, key)
        outage, = [item for item in correlate(db) if item.service == "payments"]
        scoped = reconcile(db, key, outage)
        assert db.scalar(select(func.count()).select_from(SourceEvent).where(
            SourceEvent.source == "payments", SourceEvent.processed_at.is_not(None))) == 18
        assert full == scoped
        expected = {json.loads(line)["duplicate_trip"] for line in
                    (NYC_EXPORT / "evaluation/payments.jsonl").read_text().splitlines()}
        assert {r["trip_id"] for r in full["affected"]} == expected
        assert full["rider_count"] == 1 and full["needs_review"] == 0
        item, = full["affected"]
        assert db.get(RiderAlias, "R-301").alias == item["rider"]
        assert item["currency"] == "INR" and item["unresolved_cents"] == 38000


@pytest.mark.anyio
async def test_v4_tool_reads(pipeline):
    import time
    from app.models import LoginSession
    from app.security.access import digest
    from app.tools.mcp_server import connect

    engine, _ = pipeline
    cookie = secrets.token_urlsafe(32)
    with Session(engine) as db, db.begin():
        db.add(LoginSession(token_hash=digest(cookie), account_id="OP-01", expires_at=int(time.time())+300))
    refs = sorted(development_cases())
    assert len(refs) == 10
    for ref in refs:
        async with connect(engine, cookie, agent="support", task="fare_dispute", ticket_id=ref) as (mcp, args):
            for name, required in (("trip_summary", "pickup_zone"), ("route_summary", "samples"),
                                   ("fare_breakdown", "fixed_cents"), ("payment_status", "events")):
                result = await mcp.call_tool(name, args)
                assert not result.isError and required in result.structuredContent
                assert not any(field in str(result) for field in (
                    "driver_id", "rider_id", "payment_id", "description", "latlon", "provenance"))


@pytest.mark.anyio
@pytest.mark.parametrize("offline", [False, True], ids=["configured", "no-model"])
async def test_development_fares(pipeline, offline, monkeypatch, tmp_path):
    import time
    from app.agents.support import investigate
    from app.services.evidence import search
    from app.models import LoginSession
    from app.security.access import digest

    engine, _ = pipeline
    cookie = secrets.token_urlsafe(32)
    with Session(engine) as db, db.begin():
        db.add(LoginSession(token_hash=digest(cookie), account_id="OP-01", expires_at=int(time.time())+300))
    refs = sorted(development_cases())

    if offline:
        monkeypatch.setattr(search, "MODEL", tmp_path / "absent")
    # Finish all predictions before opening the development answer file.
    with patch.object(search, "rank", wraps=search.rank) as ranking:
        results = {ref: await investigate(engine, cookie, ref) for ref in refs}
        assert {len(call.args[2]) for call in ranking.call_args_list} == {6}
        assert len({call.args[3] for call in ranking.call_args_list}) == 3
    labels = (NYC_EXPORT / "evaluation/development_disputes.jsonl").read_text().splitlines()
    assert len(results) == len(labels) == 10
    for label in map(json.loads, labels):
        result = results[canonical_ticket_id(label["case_id"])]
        assert result["recommendation"] == label["gt_decision"], label["scenario"]
        # Gaps, delays and ordinary detours must not trigger the jump investigation.
        if label["scenario"] == "jump":
            assert result["gps_review"]["uncertainty"] == "unexplained_jump"
        else:
            assert "gps_review" not in result
        assert result.get("amount") == (label["amount"] or ("0.00" if label["gt_decision"] == "no_refund" else None))
        if "amount" in result:
            if offline:
                assert result["retrieval_mode"] == "bm25_only"
            assert 1 <= len(result["policy_clauses"]) <= 2
            assert result["policy_summary"] == result["policy_clauses"][0]
            assert result["currency"] == "USD" and result["evidence"][1].startswith("NYC-fare-v")
        assert not any(k in json.dumps(result) for k in ('"lat"', '"lon"', 'payment_id', 'rider_id', 'driver_id'))


def test_unverified_fare_policy(pipeline):
    from app.services.evidence.fares import tariff

    engine, _ = pipeline
    with Session(engine) as db:
        fare = db.scalar(select(SourceEvent.payload).where(
            SourceEvent.source == "fares", SourceEvent.payload["city"].as_string() == "NYC"))
        trip = db.get(SourceEvent, ("trips", fare["trip_id"])).payload
        policy = db.get(SourceEvent, ("policies", fare["policy_id"])).payload
        assert tariff(trip, fare, policy)["currency"] == "USD"
        for change in ({"effective_to": trip["pickup_time"]}, {"city": "other"},
                       {"version": 99}, {"clauses": ["changed"]}):
            with pytest.raises(ValueError):
                tariff(trip, fare, dict(policy, **change))


def test_scoped_related_evidence(pipeline):
    from datetime import datetime, timezone
    from app.services.evidence.search import similar

    engine, _ = pipeline
    start = datetime(2025, 1, 1, tzinfo=timezone.utc)
    end = datetime(2027, 1, 1, tzinfo=timezone.utc)
    with Session(engine) as db:
        allowed = development_cases()
        allowed.update(i.incident_id for i in correlate(db, record=False))
    with patch("app.services.evidence.search.correlate", wraps=correlate) as rebuild:
        hits = similar(engine, "OP-01", "NYC", "fare", start, end)
        assert rebuild.call_count == 1
    assert hits and set(hits) <= allowed
    assert not similar(engine, "OP-01", "Bengaluru", "fare", start, end)
    assert not similar(engine, "ADM-01", "NYC", "safety", start, end)
