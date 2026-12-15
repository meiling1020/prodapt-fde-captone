"""Incident rules on isolated, synthetic operational evidence."""

from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import IncidentRevision
from app.services.operations.incidents import correlate, rank
from app.services.operations.ingest import Importer, drain
from scripts.operations_data import bengaluru

pytestmark = pytest.mark.anyio
START = datetime(2026, 12, 12, 12, 30, tzinfo=timezone.utc)


def alert(ref, seconds=0, zone="A", city="Bengaluru", service="payments", family="timeout_retry"):
    return dict(event_id=ref, city=city, zone=zone, service=service, error_family=family,
                occurred_at=(START+timedelta(seconds=seconds)).isoformat())


def ticket(event, ref, text="Synthetic marker"):
    row = event.copy()
    row.pop("event_id")
    return dict(row, ticket_id=ref, text=text, bitext_row=1, channel="chat", trip_id="T-301")


def snapshot(engine, minutes=30):
    with Session(engine) as db, db.begin():
        return correlate(db, minutes)


async def test_scope_and_controls(access):
    _, engine, _ = access
    loader = Importer(engine)
    loader.trips["T-301"] = next(bengaluru())
    rows = [alert("a"), alert("b", zone="B"), alert("c", zone="C"),
            alert("d", city="other"), alert("e", family="timeout"),
            alert("f", service="maps", family="route_offset"),
            alert("g", service="maps", family="route_offset", zone="B")]
    loader.ingest("alerts", rows + rows)
    loader.ingest("tickets", [ticket(r, "k"+r["event_id"]) for r in rows if r["zone"] != "C"] + [
        ticket(alert("x", family="other"), "unrelated"),
        ticket(rows[0], "urgent", "I cannot exit right now."),
    ])
    assert snapshot(engine) == []  # Pending events and safety reports are excluded.
    drain(engine)
    items = snapshot(engine)
    assert len(items) == 6
    merged, = [i for i in items if len(i.zones) > 1]
    assert [z.zone for z in merged.zones] == ["A", "B"]
    assert merged.ticket_count == merged.alert_count == 2
    assert len([i for i in items if i.service == "maps"]) == 2
    assert sum(i.ticket_count for i in items) == 6
    assert sum(i.alert_count for i in items) == 7
    assert all(marker not in repr(items) for marker in ("Synthetic marker", "unrelated", "urgent", "T-301"))


async def test_board_is_protected_and_projects_aggregate_evidence(access, sign_in):
    client, engine, _ = access
    loader = Importer(engine)
    known = alert("private-alert-id")
    loader.ingest("alerts", [known, alert("unknown-zone", zone="private-zone", city="NYC")])
    loader.trips["T-301"] = next(bengaluru())
    loader.ingest("tickets", [ticket(known, "private-ticket-id", "private-ticket-text")])
    drain(engine)
    assert (await client.get("/incidents")).status_code == 401
    for account in ("D-100", "ADM-01"):
        await sign_in(account)
        assert (await client.get("/incidents")).status_code == 403
    await sign_in()
    assert (await client.get("http://test/incidents")).status_code == 403
    response = (await client.get("/incidents?city=Bengaluru"))
    assert response.status_code == 200 and response.headers["cache-control"] == "no-store"
    incident, = response.json()["items"]
    assert incident["zones"] == ["A"] and incident["alert_count"] == incident["ticket_count"] == 1
    assert set(incident) == {"incident_id", "city", "service", "start", "end", "zones",
                             "alert_count", "ticket_count", "ranked_causes", "uncertainty"}
    assert "private-" not in response.text
    nyc, = (await client.get("/incidents?city=NYC")).json()["items"]
    assert nyc["zones"] == []
    with Session(engine) as db:
        assert db.scalar(select(IncidentRevision)) is None


@pytest.mark.parametrize("gap,linked", [(300, True), (301, False)])
async def test_adjacent_windows_and_boundaries(access, gap, linked):
    _, engine, _ = access
    loader = Importer(engine)
    loader.ingest("alerts", [alert("right", 1800), alert("left", 1800-gap)])
    drain(engine)
    left, right = snapshot(engine)
    assert left.end == right.start == START+timedelta(minutes=30)
    assert left.zones[0].alerts == ["left"] and right.zones[0].alerts == ["right"]
    assert left.zones[0].linked_windows == ([right.start.isoformat()] if linked else [])
    assert right.zones[0].linked_windows == ([left.start.isoformat()] if linked else [])
    assert snapshot(engine, 15)[0].end-left.start == timedelta(minutes=30)
    assert snapshot(engine, 15)[0].start == START+timedelta(minutes=15)
    with pytest.raises(ValueError):
        snapshot(engine, 0)


async def test_change_audit_and_duplicate_replay(access):
    _, engine, _ = access
    loader = Importer(engine)
    loader.ingest("alerts", [alert("newer", 100)])
    drain(engine)
    initial, = snapshot(engine)
    loader.ingest("alerts", [alert("earlier", 20), alert("newer", 100)])
    drain(engine)
    revised, = snapshot(engine)
    assert revised.incident_id == initial.incident_id
    assert revised.zones[0].alerts == ["earlier", "newer"]
    assert snapshot(engine) == [revised]
    with Session(engine) as db:
        entries = db.scalars(select(IncidentRevision).order_by(IncidentRevision.alert_count)).all()
        assert [(e.event, e.alert_count) for e in entries] == [("initial", 1), ("late_update", 2)]


async def test_unrelated_bursts_in_same_window(access):
    _, engine, _ = access
    loader = Importer(engine)
    loader.trips["T-301"] = next(bengaluru())
    rows = [alert("a"), alert("b", 1799, zone="B")]
    loader.ingest("alerts", rows)
    loader.ingest("tickets", [ticket(r, "k"+r["event_id"]) for r in rows])
    drain(engine)
    assert len(snapshot(engine)) == 2


async def test_uncertainty_and_evidence_weights():
    assert rank("other", "unrecognised", 1, 0) == ([], "unknown")
    candidates, status = rank("other", "timeout_retry", 2, 0)
    assert status == "tie" and candidates[0]["score"] == candidates[1]["score"]
    causes, status = rank("payments", "timeout_retry", 2400, 5)
    assert status == "hypothesis" and causes[0]["cause"] == "payment_outage"
    assert causes == rank("payments", "timeout_retry", 1, 1)[0]
    assert causes[0]["score"] > rank("payments", "timeout_retry", 0, 0)[0][0]["score"]


async def test_late_zone_changes_anchor_without_losing_history(access):
    _, engine, _ = access
    loader = Importer(engine)
    loader.trips["T-301"] = next(bengaluru())
    for i, event in enumerate([alert("later", 30, "B"), alert("earlier", 0, "A")], 1):
        loader.ingest("alerts", [event])
        loader.ingest("tickets", [ticket(event, f"k{i}")])
        drain(engine)
        current, = snapshot(engine)
        assert current.alert_count == current.ticket_count == i
    with Session(engine) as db:
        assert db.scalar(select(IncidentRevision.event).where(
            IncidentRevision.incident_id == current.incident_id)) == "late_update"
