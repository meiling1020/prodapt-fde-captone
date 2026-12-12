"""Local-only check against frozen v4. Runtime never opens the answer key."""

import json
from datetime import timedelta
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import IncidentRevision
from app.services.incidents import correlate
from scripts.ingest_data import V4, import_v4


@pytest.mark.anyio
async def test_development_incidents(access):
    _, engine, _ = access
    result = import_v4(engine)
    assert all(not counts["rejected"] for counts in result["sources"].values())
    with Session(engine) as db, db.begin():
        items = correlate(db)
    with Session(engine) as db, db.begin():
        assert correlate(db) == items
        assert len(db.scalars(select(IncidentRevision)).all()) == 5

    # Score predictions by exact membership, independent of their ordering.
    labels = (V4 / "evaluation/incidents.jsonl").read_text().splitlines()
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
