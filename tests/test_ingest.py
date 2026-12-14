"""Small synthetic replay checks for CI, independent of the local downloads."""

import secrets
import sqlite3
from datetime import timedelta
from io import StringIO

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import open_database
from app.models import AuditEvent, Ticket, ReportOriginal, SafetyQueueItem, SourceEvent
from app.services.operations.ingest import Importer, drain, evidence
from scripts.generate_data import bengaluru
from scripts.ingest_data import csv_trips

pytestmark = pytest.mark.anyio


def example(engine):
    importer = Importer(engine, {"A": (12.95, 77.58), "B": (12.97, 77.59)})
    trip = next(bengaluru())
    rows = [trip.model_dump(mode="json")]
    assert importer.ingest("trips", rows)["accepted"] == 1
    plan = dict(trip_id=trip.trip_id, interval_seconds=4, expected=151)
    assert importer.ingest("traces", [plan])["accepted"] == 1
    return importer, trip


def point(trip, seq):
    return dict(trip_id=trip.trip_id, sequence=seq, lat=12.95, lon=77.58,
                occurred_at=(trip.pickup_time+timedelta(seconds=4*seq)).isoformat())


async def test_late_stream_and_identity(access, monkeypatch):
    client, engine, _ = access
    _, trip = example(engine)
    assert drain(engine) == 2
    batch = dict(version="v4", source="points", records=[point(trip, 2), point(trip, 0)])
    monkeypatch.delenv("COPILOT_INGEST_TOKEN", raising=False)
    assert (await client.post("/events", json=batch)).status_code == 401
    key = secrets.token_urlsafe(32)
    monkeypatch.setenv("COPILOT_INGEST_TOKEN", key)
    headers = {"Authorization": "Bearer "+key}
    assert (await client.post("/events", json=batch)).status_code == 401
    assert (await client.post("http://test/events", headers=headers, json=batch)).status_code == 403
    for extra in (dict(version="v3"), dict(source="evaluation"), dict(records=[{}]*251)):
        assert (await client.post("/events", headers=headers, json=dict(batch, **extra))).status_code == 422
    assert (await client.post("/events", headers=headers, json=batch)).json()["accepted"] == 2
    with Session(engine) as db:
        old, _ = evidence(db, "points", trip.trip_id)
    batch["records"] = [point(trip, 1), point(trip, 2), dict(point(trip, 2), lon=77.7),
                        dict(point(trip, 0), trip_id="missing"), dict(point(trip, 0), gt_decision=True)]
    result = await client.post("/events", headers=headers, json=batch)
    assert result.json() == dict(accepted=1, duplicate=1, rejected=3,
                                 unknown_trip=1, id_conflict=1, invalid_record=1)
    with Session(engine) as db:
        new, rows = evidence(db, "points", trip.trip_id)
        assert new != old and [r["sequence"] for r in rows] == [0, 1, 2]
        assert "pickup_latlon" not in db.get(SourceEvent, ("trips", trip.trip_id)).payload


async def test_pending_recovery_and_conflict(access):
    _, engine, _ = access
    importer, trip = example(engine)
    row = point(trip, 0)
    assert importer.ingest("points", [row, row]) == dict(accepted=1, duplicate=1, rejected=0)
    with engine.begin() as db:
        db.exec_driver_sql("""CREATE TRIGGER fail_publish BEFORE UPDATE ON restricted_source_events
                              BEGIN SELECT RAISE(ABORT, 'simulated interruption'); END""")
    with pytest.raises(IntegrityError):
        drain(engine)
    engine.dispose()
    with Session(engine) as db:
        assert evidence(db, "points", trip.trip_id)[1] == []
    with engine.begin() as db:
        db.exec_driver_sql("DROP TRIGGER fail_publish")
    assert drain(engine, size=1) == 3
    assert drain(engine) == 0
    assert importer.ingest("points", [dict(row, lon=1)])["id_conflict"] == 1


async def test_source_safety_bypasses_backlog_and_rolls_back(access, caplog):
    _, engine, _ = access
    importer, _ = example(engine)
    form = dict(ticket_id="TKT-S-unknown", type="safety", trip_id="T-unknown",
                description="I cannot exit safely. Restricted marker.",
                reported_at="2026-12-12T12:30:00Z")
    with engine.begin() as db:
        db.exec_driver_sql("""CREATE TRIGGER fail_receipt BEFORE INSERT ON safety_queue
                              BEGIN SELECT RAISE(ABORT, 'simulated interruption'); END""")
    with pytest.raises(IntegrityError):
        importer.ingest("safety", [form])
    with Session(engine) as db:
        assert db.get(SourceEvent, ("safety", form["ticket_id"])) is None
        assert db.get(Ticket, form["ticket_id"]) is None
    with engine.begin() as db:
        db.exec_driver_sql("DROP TRIGGER fail_receipt")
    assert importer.ingest("safety", [form, form]) == dict(accepted=1, duplicate=1, rejected=0)
    with Session(engine) as db:
        key = form["ticket_id"]
        event = db.get(SourceEvent, ("safety", key))
        assert event.processed_at and event.payload["access_label"] == "safety"
        assert db.get(ReportOriginal, key).needs_trip_follow_up
        assert db.get(SafetyQueueItem, key).severity == "S1"
        assert db.scalar(select(SourceEvent).where(SourceEvent.processed_at.is_(None)))
        assert "Restricted marker" not in str(event.payload) + caplog.text


async def test_link_and_schema_denials(access):
    _, engine, _ = access
    importer, trip = example(engine)
    bad = dict(trip.model_dump(mode="json"), pickup_zone="unknown")
    assert importer.ingest("trips", [bad])["unknown_zone"] == 1
    assert importer.ingest("points", [point(trip, 151)])["unknown_sample"] == 1
    assert importer.ingest("points", [dict(point(trip, 1), sequence=0)])["invalid_sample_time"] == 1
    assert importer.ingest("safety", [{"access_label": "support"}])["invalid_record"] == 1
    assert importer.ingest("traces", [dict(trip_id=trip.trip_id, expected=2,
                                          interval_seconds=4)])["invalid_schedule"] == 1


async def test_legacy_ticket_migration_preserves_children(tmp_path):
    path = tmp_path / "legacy.sqlite3"
    from contextlib import closing

    # Build the old schema directly, including its original foreign key names.
    with closing(sqlite3.connect(path)) as conn:
        conn.executescript("""
            PRAGMA foreign_keys=ON;
            CREATE TABLE accounts (id VARCHAR PRIMARY KEY);
            CREATE TABLE cases (id VARCHAR PRIMARY KEY, access_label VARCHAR NOT NULL,
                assigned_to VARCHAR NOT NULL REFERENCES accounts(id), category VARCHAR NOT NULL);
            CREATE TABLE audit_events (id INTEGER PRIMARY KEY,
                case_id VARCHAR NOT NULL REFERENCES cases(id),
                event VARCHAR NOT NULL, occurred_at VARCHAR NOT NULL);
            INSERT INTO accounts VALUES ('OP-01');
            INSERT INTO cases VALUES ('C-old', 'support', 'OP-01', 'route');
            INSERT INTO audit_events VALUES (1, 'C-old', 'report_received', '2026-12-12T12:30:00Z');
        """)
    engine = open_database(path)
    with Session(engine) as db:
        old = db.get(Ticket, "TKT-old")
        assert old.assigned_to == "OP-01" and old.status == "open"
        assert old.created_at == "2026-12-12T12:30:00Z"
        assert db.scalars(select(AuditEvent)).one().ticket_id == "TKT-old"
        db.add(Ticket(id="TKT-new", category="safety", access_label="safety"))
        db.commit()
        assert db.connection().exec_driver_sql("PRAGMA foreign_keys").scalar() == 1
    engine.dispose()


async def test_ticket_safety_commits_before_stream_continues(access):
    _, engine, _ = access
    importer, trip = example(engine)
    ticket = dict(ticket_id="K-1", channel="chat", text="Payment timeout", bitext_row=1,
                  trip_id=trip.trip_id, city="Bengaluru", zone="A", service="payments",
                  error_family="timeout", occurred_at=trip.dropoff_time.isoformat())

    def stream():
        yield ticket
        yield dict(ticket, ticket_id="K-2", text="The driver is refusing to let me out right now.")
        with Session(engine) as db:
            assert db.get(SafetyQueueItem, "TKT-K-2").severity == "S1"
            assert db.get(SourceEvent, ("tickets", "K-1")) is None
            assert "text" not in db.get(SourceEvent, ("tickets", "K-2")).payload

    assert importer.ingest("tickets", stream())["accepted"] == 2


async def test_csv_trip_reader_accepts_sample_and_rejects_bad_number(access):
    _, engine, _ = access
    importer = Importer(engine, {"A": (12.95, 77.58), "B": (12.97, 77.59)})
    # Exercise CSV as a separate input format, including a quoted source field.
    header = ("trip_id,rider_id,driver_id,request_time,pickup_time,dropoff_time,pickup_zone,"
              "dropoff_zone,trip_miles,trip_time,estimated_fare,final_fare,currency,provenance,evidence_version")
    row = ('T-1,R-1,D-1,2026-01-01T12:00:00Z,2026-01-01T12:01:00Z,2026-01-01T12:11:00Z,'
           'A,B,2.5,600,380.00,410.25,INR,"synthetic,CSV",v1')
    stream = StringIO("\n".join([header, row, row.replace("2.5,", "bad,")]))
    counts = importer.ingest("trips", csv_trips(stream))
    assert counts == dict(accepted=1, duplicate=0, rejected=1, invalid_record=1)
    assert importer.trips["T-1"].provenance == "synthetic,CSV"
    assert str(importer.trips["T-1"].final_fare) == "410.25"
