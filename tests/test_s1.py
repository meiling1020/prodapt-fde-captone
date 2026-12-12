"""S1 routing must work with only the local application and SQLite."""

import asyncio
import logging
import socket
from datetime import datetime, timedelta, timezone
from time import monotonic
from uuid import uuid4

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Account, AuditEvent, Case, ReportOriginal, SafetyQueueItem
from app.routers import reports
from app.services.intake import SAMPLES

pytestmark = pytest.mark.anyio
HEADERS = {"X-Copilot-Request": "1"}
FIXTURE = {"fixture": "C-202"}


async def login(access, key):
    client, _, passwords = access
    response = await client.post("/auth/login", headers=HEADERS,
                                 json={"account_id": key, "password": passwords[key]})
    assert response.status_code == 200


async def test_s1_offline_once_with_durable_deadline(access, monkeypatch, caplog):
    client, engine, _ = access

    def offline(*args):
        pytest.fail("Unexpected network connection during local escalation")

    # Block outbound connections while HTTPX calls the app in-process.
    monkeypatch.setattr(socket.socket, "connect", offline)
    caplog.set_level(logging.INFO, logger=reports.__name__)
    before = datetime.now(timezone.utc)
    started = monotonic()
    response = await client.post("/reports", headers=HEADERS, json=FIXTURE)
    assert response.json() == {"case_id": "C-202", "message": "We received your report."}

    # A separate connection must see the committed entry before any reviewer logs in.
    engine.dispose()
    with Session(engine) as db:
        row = db.get(SafetyQueueItem, "C-202")
        validated = datetime.fromisoformat(row.validated_at)
        received = datetime.fromisoformat(row.queue_received_at)
        deadline = datetime.fromisoformat(row.queue_deadline)
        assert before <= validated <= received <= datetime.now(timezone.utc) <= deadline
        assert deadline - validated == timedelta(seconds=60)
        assert monotonic() - started <= 60
        assert row.severity == "S1" and row.human_acknowledged_at is None
        assert db.get(ReportOriginal, "C-202").submitted_type == "fare_dispute"
        assert db.get(Case, "C-202").access_label == "safety"

    replay = SAMPLES["C-202"].model_dump(mode="json")
    assert (await client.post("/reports", headers=HEADERS, json=replay)).json() == response.json()
    assert caplog.text.count("deadline_missed=False") == 1
    with Session(engine) as db:
        events = db.scalars(select(AuditEvent.event).where(AuditEvent.case_id == "C-202"))
        assert sorted(events) == ["report_received", "s1_queued"]

    await login(access, "ADM-01")
    queue = await client.get("/safety")
    assert queue.headers["cache-control"] == "no-store"
    item, = queue.json()["items"]
    assert item["case_id"] == "C-202" and item["severity"] == "S1"
    assert item["queue_received_at"] == received.isoformat()
    assert item["queue_deadline"] == deadline.isoformat()
    assert item["human_acknowledged_at"] is None and item["needs_trip_follow_up"]
    assert item["next_15_minutes"] and item["policy"]
    assert (await client.get("/safety")).json() == queue.json()
    for value in (replay["description"], replay["rider_id"]):
        if value in queue.text + caplog.text:
            pytest.fail("Private input appeared in queue or logs")


async def test_queue_access_and_revocation(access):
    client, engine, _ = access
    assert (await client.post("/reports", headers=HEADERS, json=FIXTURE)).status_code == 200
    assert (await client.get("/safety")).status_code == 401
    assert (await client.get("http://test/safety")).status_code == 403
    for key in ("OP-01", "OP-02", "D-100"):
        await login(access, key)
        assert (await client.get("/safety")).status_code == 403
        assert (await client.get("/cases/C-202")).status_code in (403, 404)
    await login(access, "ADM-01")
    with Session(engine) as db:
        db.get(Case, "C-202").assigned_to = "OP-01"
        db.commit()
    assert (await client.get("/safety")).json() == {"items": []}
    with Session(engine) as db:
        db.get(Account, "ADM-01").grants = []
        db.commit()
    assert (await client.get("/safety")).status_code == 401
    await login(access, "ADM-01")
    assert (await client.get("/safety")).status_code == 403


async def test_urgent_signals_override_category_and_unknowns_wait_for_review(access):
    client, _, _ = access
    await login(access, "OP-01")
    base = SAMPLES["C-101"].model_dump(mode="json")
    for description, flags in [
        ("Safety concern", {}),
        ("I can’t get out safely", {"immediate_danger": False}),
        ("Please help", {"immediate_danger": True}),
        ("Please help", {"ongoing": True, "injury": True}),
    ]:
        body = {**base, "description": description, "safety_indicators": flags}
        assert (await client.post("/reports", headers=HEADERS, json=body)).status_code == 200
    await login(access, "ADM-01")
    items = (await client.get("/safety")).json()["items"]
    # The ordinary seeded fare case stays out. Urgent cases precede the earlier review.
    assert [item["severity"] for item in items] == ["S1", "S1", "S1", None]
    assert items[-1]["queue_deadline"] is None
    assert items[-1]["reason"] == "needs_review"


async def test_concurrent_custom_retries_and_conflict(access):
    client, engine, _ = access
    await login(access, "OP-01")
    headers = {**HEADERS, "Idempotency-Key": str(uuid4())}
    body = {**SAMPLES["C-202"].model_dump(mode="json"), "description": "I am trapped"}
    responses = await asyncio.gather(*(
        client.post("/reports", headers=headers, json=body) for _ in range(3)
    ))
    assert all(response.status_code == 200 for response in responses)
    assert len({response.json()["case_id"] for response in responses}) == 1
    body["description"] = "Different report"
    assert (await client.post("/reports", headers=headers, json=body)).status_code == 409
    with Session(engine) as db:
        assert db.scalars(select(SafetyQueueItem)).one().severity == "S1"
        assert db.scalars(select(AuditEvent).where(AuditEvent.event == "s1_queued")).one()


async def test_failed_queue_write_rolls_back_and_retry_succeeds(access, caplog):
    client, engine, _ = access
    with engine.begin() as connection:
        connection.exec_driver_sql("""
            CREATE TRIGGER reject_queue BEFORE INSERT ON safety_queue
            BEGIN SELECT RAISE(ABORT, 'test failure'); END
        """)
    response = await client.post("/reports", headers=HEADERS, json=FIXTURE)
    assert response.status_code == 503
    assert response.json() == {"detail": "Report intake unavailable"}
    assert "Report intake failed" in caplog.text
    with Session(engine) as db:
        for model in (Case, ReportOriginal, SafetyQueueItem):
            assert db.get(model, "C-202") is None
        assert db.scalar(select(AuditEvent).where(AuditEvent.case_id == "C-202")) is None
    with engine.begin() as connection:
        connection.exec_driver_sql("DROP TRIGGER reject_queue")
    assert (await client.post("/reports", headers=HEADERS, json=FIXTURE)).status_code == 200
    with Session(engine) as db:
        assert db.scalars(select(SafetyQueueItem)).one().severity == "S1"


async def test_delayed_commit_alert_keeps_urgent_case(access, monkeypatch, caplog):
    client, engine, _ = access
    # Simulate a slow commit without sleeping or changing the wall clock.
    delays = iter([0, 61])
    monkeypatch.setattr(reports, "monotonic", lambda: monotonic() + next(delays))
    assert (await client.post("/reports", headers=HEADERS, json=FIXTURE)).status_code == 200
    assert "deadline_missed=True" in caplog.text
    with Session(engine) as db:
        assert db.get(SafetyQueueItem, "C-202").severity == "S1"


@pytest.mark.parametrize("description,severity", [
    ("The driver is refusing to let me out right now.", "S1"),
    ("The driver keeps driving even though I have repeatedly asked him to stop.", None),
    ("I was trapped earlier but I am safe now.", None),
    ("I was trapped earlier but I am safe now. I cannot exit right now.", "S1"),
])
async def test_mislabelled_regressions(access, description, severity):
    client, engine, _ = access
    await login(access, "OP-01")
    body = SAMPLES["C-101"].model_dump(mode="json")
    body.update(description=description, safety_indicators={"immediate_danger": False})
    response = await client.post("/reports", headers=HEADERS, json=body)
    assert response.status_code == 200
    ref = response.json()["case_id"]
    assert (await client.get("/cases/"+ref)).status_code == 404
    with Session(engine) as db:
        item = db.get(SafetyQueueItem, ref)
        assert item.severity == severity and item.human_acknowledged_at is None
        if severity:
            assert item.queue_received_at <= item.queue_deadline
