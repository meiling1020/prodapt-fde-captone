"""Explicit offline replay using the frozen v4 development split in a temporary DB."""

from collections import Counter

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import AuditEvent, Case, SafetyQueueItem, SourceEvent
from scripts.ingest_data import import_v4


@pytest.mark.anyio
async def test_v4_import_and_replay(access):
    _, engine, _ = access
    first = import_v4(engine)
    print(first)
    with Session(engine) as db:
        totals = dict(db.execute(select(SourceEvent.source, func.count()).group_by(SourceEvent.source)).all())
        queue = Counter(db.scalars(select(SafetyQueueItem.severity)))
        audits = db.scalar(select(func.count()).select_from(AuditEvent))
        assert db.scalar(select(func.count()).select_from(SourceEvent).where(SourceEvent.processed_at.is_(None))) == 0
        assert not db.scalar(select(Case.id).where(Case.access_label == "support", Case.id.like("C-S-%")))
        print("queue", queue, "audits", audits)
    engine.dispose()
    replay = import_v4(engine)
    print(replay)
    assert replay["published"] == 0
    assert totals == {k: v["accepted"] for k, v in first["sources"].items()}
    assert totals == dict(zones=265, trips=40003, safety=200, policies=20, traces=2000,
                          points=35838, alerts=600, tickets=20000, payments=16, fares=10, disputes=10)
    assert queue == {None: 150, "S1": 50}
    assert first["published"] == sum(totals.values()) - 210
    for source, result in first["sources"].items():
        assert result["rejected"] == 0
        assert result["duplicate"] == int(source == "payments")
        assert replay["sources"][source] == dict(accepted=0, rejected=0,
                                                duplicate=result["accepted"]+result["duplicate"])
    with Session(engine) as db:
        for item in db.scalars(select(SafetyQueueItem)):
            assert item.human_acknowledged_at is None
            assert db.get(Case, item.case_id).access_label == "safety"
            if item.severity == "S1":
                assert item.validated_at <= item.queue_received_at <= item.queue_deadline
        pdf = db.get(SourceEvent, ("policies", "NYC-fare-v2")).payload
        assert any("earlier corrections" in line for line in pdf["clauses"])
        assert db.scalar(select(func.count()).select_from(AuditEvent)) == audits
        assert Counter(db.scalars(select(SafetyQueueItem.severity))) == queue
        assert db.scalar(select(func.count()).select_from(SourceEvent)) == sum(totals.values())
