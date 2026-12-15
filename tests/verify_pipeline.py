"""Explicit offline replay using the operations development split in a temporary DB."""

import json
import re
import secrets
from collections import Counter
from unittest.mock import patch

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database import open_database
from app.models import AuditEvent, Ticket, SafetyQueueItem, SourceEvent
from app.services.operations.incidents import correlate
from app.ticket_ids import NUMBERED_TICKET_ID_PATTERN
from scripts.build_operations_dataset import OUTPUT, import_operations
from scripts.operations_data import rows


def development_cases(db):
    fares = {item["trip_id"] for item in rows(OUTPUT / "development", "fares")}
    return dict(db.execute(select(SourceEvent.trip_id, SourceEvent.reference).where(
        SourceEvent.source == "disputes", SourceEvent.trip_id.in_(fares),
    )).all())


@pytest.fixture(scope="module")
def pipeline(tmp_path_factory, seed_database):
    # Both checks use one development import. Only the replay check imports again.
    engine = open_database(tmp_path_factory.mktemp("pipeline") / "operations.sqlite3")
    try:
        seed_database(engine)
        first = import_operations(engine, OUTPUT)
        assert all(not counts["rejected"] for counts in first["sources"].values())
        yield engine, first
    finally:
        engine.dispose()


def test_ledger_and_safety_replay(pipeline):
    engine, first = pipeline
    with Session(engine) as db:
        totals = dict(db.execute(select(SourceEvent.source, func.count()).group_by(SourceEvent.source)).all())
        queue = Counter(db.scalars(select(SafetyQueueItem.severity)))
        audits = db.scalar(select(func.count()).select_from(AuditEvent))
        assert db.scalar(select(func.count()).select_from(SourceEvent).where(SourceEvent.processed_at.is_(None))) == 0
        assert not db.scalar(select(Ticket.id).join(SourceEvent, SourceEvent.reference == Ticket.id)
                             .where(SourceEvent.source == "safety", Ticket.access_label == "support"))
    engine.dispose()
    replay = import_operations(engine, OUTPUT)
    assert replay["published"] == 0
    # The local seed and the frozen import coexist. Score only the imported disputes.
    seeded = Counter(trips=1, traces=1, points=97, policies=1, fares=1, payments=2, disputes=1)
    imported = Counter({k: v["accepted"] for k, v in first["sources"].items()})
    assert totals == imported + seeded
    assert sum(queue.values()) == imported["safety"]
    assert queue["S1"] > 0
    # Both intake sources publish their report link in the receipt transaction.
    assert first["published"] == sum(imported.values()) - imported["safety"] - imported["disputes"]
    for source, result in first["sources"].items():
        assert result["rejected"] == 0
        assert result["duplicate"] == 0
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


@pytest.mark.anyio
async def test_development_tool_reads(pipeline):
    import time
    from app.models import LoginSession
    from app.security.access import digest
    from app.tools.mcp_server import connect

    engine, _ = pipeline
    cookie = secrets.token_urlsafe(32)
    with Session(engine) as db, db.begin():
        db.add(LoginSession(token_hash=digest(cookie), account_id="OP-01", expires_at=int(time.time())+300))
        refs = sorted(development_cases(db).values())
    assert len(refs) == 10
    assert all(re.fullmatch(NUMBERED_TICKET_ID_PATTERN, ref) for ref in refs)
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
        refs = development_cases(db)

    if offline:
        monkeypatch.setattr(search, "MODEL", tmp_path / "absent")
    # Finish all predictions before opening the development answer file.
    with patch.object(search, "rank", wraps=search.rank) as ranking:
        results = {ref: await investigate(engine, cookie, ticket) for ref, ticket in refs.items()}
        assert {len(call.args[2]) for call in ranking.call_args_list} == {6}
    labels = list(rows(OUTPUT / "evaluation", "development-disputes"))
    assert len(results) == len(labels) == 10
    for label in labels:
        result = results[label["trip_id"]]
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
        allowed = set(development_cases(db).values())
        allowed.update(i.incident_id for i in correlate(db, record=False))
    with patch("app.services.evidence.search.correlate", wraps=correlate) as rebuild:
        hits = similar(engine, "OP-01", "NYC", "fare", start, end)
        assert rebuild.call_count == 1
    assert hits and set(hits) <= allowed
    assert not similar(engine, "OP-01", "Bengaluru", "fare", start, end)
    assert not similar(engine, "ADM-01", "NYC", "safety", start, end)
