"""Opt-in load drill against the real ASGI routes and a disposable SQLite database."""

import asyncio
import json
import logging
import re
import secrets
import sqlite3
from collections import Counter
from datetime import datetime, timedelta, timezone
from math import ceil
from time import monotonic
from uuid import uuid4

import httpx
import pytest
from sqlalchemy import event, select
from sqlalchemy.orm import Session

from app.main import create_app
from app.models import Account, AuditEvent, Role, SafetyQueueItem, SourceEvent, Ticket, TraceEvent
from app.routers.tickets import intake_reports
from app.security.access import PASSWORDS
from app.services.evidence import search
from app.services.evidence.routes import reconstruct
from app.services.operations.ingest import Importer, drain, evidence
from app.services.tickets.intake import SAMPLES, record_report
from scripts.datasets.operations_data import bengaluru

pytestmark = pytest.mark.anyio
USERS = 50
TICKETS = 1_000
GPS_TRIPS = 24
SAMPLES_PER_TRIP = 151
HEADERS = {"X-Copilot-Request": "1"}
ANCHORS = {"A": (12.95, 77.58), "B": (12.97, 77.59)}


def distribution(samples):
    if not samples:
        return {}
    ordered = sorted(samples)
    return {
        "count": len(ordered),
        "p50_ms": round(ordered[ceil(len(ordered) * .50) - 1], 3),
        "p95_ms": round(ordered[ceil(len(ordered) * .95) - 1], 3),
        "max_ms": round(ordered[-1], 3),
    }


class Requests:
    def __init__(self):
        self.latencies = []
        self.statuses = Counter()
        self.active = self.peak = 0
        self.started = asyncio.Event()
        self.first_request = self.last_response = 0.0
        self.full_wave = asyncio.Event()

    async def post(self, client, path, body, headers=HEADERS):
        started = monotonic()
        self.active += 1
        self.peak = max(self.active, self.peak)
        if not self.started.is_set():
            self.first_request = started
        self.started.set()
        if self.active == USERS:
            self.full_wave.set()
        try:
            response = await client.post(path, json=body, headers=headers)
            self.statuses[response.status_code] += 1
            return response
        finally:
            self.last_response = monotonic()
            self.latencies.append((self.last_response - started) * 1000)
            self.active -= 1

    def summary(self):
        errors = sum(count for code, count in self.statuses.items() if code >= 400)
        elapsed = self.last_response - self.first_request
        return {**distribution(self.latencies), "peak_in_flight": self.peak,
                "http_statuses": dict(self.statuses), "error_rate": errors / len(self.latencies),
                "seconds": round(elapsed, 3), "requests_per_second": round(len(self.latencies) / elapsed, 3)}


def measure_sqlite(engine):
    first_intake_write = []
    busy = []

    @event.listens_for(engine, "before_cursor_execute")
    def start(connection, cursor, statement, parameters, context, executemany):
        if statement.startswith("INSERT INTO restricted_rider_aliases"):
            context.load_started = monotonic()

    @event.listens_for(engine, "after_cursor_execute")
    def end(connection, cursor, statement, parameters, context, executemany):
        if hasattr(context, "load_started"):
            first_intake_write.append((monotonic() - context.load_started) * 1000)

    @event.listens_for(engine, "handle_error")
    def failure(context):
        code = getattr(context.original_exception, "sqlite_errorcode", 0)
        if (code & 0xFF) in (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED):
            busy.append(code)

    return first_intake_write, busy


def seed_load(engine, seed_database):
    passwords = seed_database(engine)
    password = secrets.token_urlsafe()
    password_hash = PASSWORDS.hash(password)
    operators = []
    with Session(engine) as db, db.begin():
        for i in range(USERS):
            operator, ticket = f"OP-LOAD-{i:02d}", f"TKT-{8_000 + i}"
            db.add(Account(id=operator, role=Role.SUPPORT, grants=[], password_hash=password_hash))
            db.flush()
            record_report(db, SAMPLES["TKT-101"], source_ticket_id=ticket, verified_rider_trip=True)
            db.get(Ticket, ticket).assigned_to = operator
            operators.append((operator, ticket))

    template = next(bengaluru())
    trips = [template.model_copy(update={"trip_id": f"T-LOAD-{i:02d}"}) for i in range(GPS_TRIPS + 1)]
    loader = Importer(engine, ANCHORS)
    assert loader.ingest("trips", [trip.model_dump(mode="json") for trip in trips])["accepted"] == len(trips)
    traces = [dict(trip_id=trip.trip_id, interval_seconds=4, expected=SAMPLES_PER_TRIP,
                   planned_metres=2500, planned_seconds=600) for trip in trips]
    assert loader.ingest("traces", traces)["accepted"] == len(traces)
    assert drain(engine) == len(trips) + len(traces)
    return operators, password, passwords, trips


def point_batch(trip):
    # Submit in reverse event order. Reconstruction must restore the full sequence.
    return [
        {"trip_id": trip.trip_id, "sequence": i, "occurred_at": (trip.pickup_time + timedelta(seconds=4 * i)).isoformat(),
         "lat": 12.95 + .02 * i / (SAMPLES_PER_TRIP - 1), "lon": 77.58 + .01 * i / (SAMPLES_PER_TRIP - 1)}
        for i in reversed(range(SAMPLES_PER_TRIP))
    ]


async def login(client, account, password):
    client.cookies.clear()
    response = await client.post("/auth/login", json={"account_id": account, "password": password}, headers=HEADERS)
    assert response.status_code == 200
    return dict(client.cookies)


async def post_reports(client, count, concurrency, stats, report):
    async def submit():
        return await stats.post(client, "/reports", report, {**HEADERS, "Idempotency-Key": str(uuid4())})

    responses = []
    for offset in range(0, count, concurrency):
        size = min(concurrency, count - offset)
        responses.extend(await asyncio.gather(*(submit() for _ in range(size))))
    return responses


def confirm_gps(db, trips):
    lags = []
    versions = {}
    for trip in trips:
        ref = trip.trip_id
        version, points = evidence(db, "points", ref)
        assert [row["sequence"] for row in points] == list(range(SAMPLES_PER_TRIP))
        trace = db.get(SourceEvent, ("traces", ref)).payload
        assert not reconstruct(trip.model_dump(mode="json"), trace, points).issue
        versions[ref] = version
        events = db.scalars(select(SourceEvent).where(SourceEvent.source == "points", SourceEvent.trip_id == ref))
        lags.extend((datetime.fromisoformat(item.processed_at) - datetime.fromisoformat(item.received_at))
                    .total_seconds() * 1000 for item in events)
    assert len(lags) == len(trips) * SAMPLES_PER_TRIP and min(lags) >= 0
    return versions, distribution(lags)


async def test_local_load_and_recovery(tmp_path, seed_database, monkeypatch, caplog):
    monkeypatch.setattr(search, "model_ready", lambda: False)
    token = secrets.token_urlsafe()
    monkeypatch.setenv("COPILOT_INGEST_TOKEN", token)
    ingest_headers = {"Authorization": f"Bearer {token}"}
    caplog.set_level(logging.INFO, logger=intake_reports.__name__)
    database = tmp_path / "load.sqlite3"
    app = create_app(database)
    async with app.router.lifespan_context(app):
        engine = app.state.engine
        operators, password, passwords, trips = seed_load(engine, seed_database)
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="https://test") as auth:
            sessions = [(ticket, await login(auth, operator, password)) for operator, ticket in operators]
        async with (
            httpx.AsyncClient(transport=transport, base_url="https://test") as rider,
            httpx.AsyncClient(transport=transport, base_url="https://test") as ingest,
        ):
            await login(rider, "R-101", passwords["R-101"])
            first_writes, busy = measure_sqlite(engine)
            report = {"type": "payment", "description": "Please check the recorded payment.",
                      "reported_at": datetime.now(timezone.utc).isoformat()}
            baseline, intake, chat, disputes, gps = (Requests() for _ in range(5))
            assert all(r.status_code == 200 for r in await post_reports(rider, 64, 1, baseline, report))
            baseline_first_write = distribution(first_writes)
            first_writes.clear()

            async def use_copilot(ticket, cookies):
                await intake.started.wait()
                async with httpx.AsyncClient(transport=transport, base_url="https://test", cookies=cookies) as user:
                    answer = await chat.post(user, "/chat", {"ticket_id": ticket, "question": "How much can I refund?"})
                    analysis = await disputes.post(user, f"/tickets/{ticket}/analysis", {})
                    return answer, analysis

            async def send_gps(batch):
                async with gps_limit:
                    response = await gps.post(ingest, "/events", {"version": "v4", "source": "points", "records": batch},
                                              ingest_headers)
                    return response

            async def submit_urgent():
                await chat.full_wave.wait()
                assert intake.active > 0 and chat.active > 0
                response = await rider.post("/reports", json=urgent, headers=urgent_headers)
                return response

            gps_limit = asyncio.Semaphore(4)
            batches = [point_batch(trip) for trip in trips]
            urgent = {**report, "type": "safety", "description": "I cannot exit the vehicle safely right now.",
                      "safety_indicators": {"immediate_danger": True}}
            urgent_headers = {**HEADERS, "Idempotency-Key": str(uuid4())}
            started = monotonic()
            async with asyncio.timeout(600):
                tickets, users, gps_results, urgent_response = await asyncio.gather(
                    post_reports(rider, TICKETS, 12, intake, report),
                    asyncio.gather(*(use_copilot(ticket, cookies) for ticket, cookies in sessions)),
                    asyncio.gather(*(send_gps(batch) for batch in batches[:-1])),
                    submit_urgent(),
                )
            elapsed = monotonic() - started
            summary = {
                "mixed_seconds": round(elapsed, 3),
                "intake_single": baseline.summary(), "intake_mixed": intake.summary(),
                "chat": chat.summary(), "dispute": disputes.summary(), "gps_batch": gps.summary(),
                "sqlite_first_intake_write_single": baseline_first_write,
                "sqlite_first_intake_write_mixed": distribution(first_writes),
                "sqlite_busy_locked": len(busy),
            }
            print(json.dumps(summary, sort_keys=True))
            assert len(tickets) == TICKETS and all(r.status_code == 200 for r in tickets)
            ids = {r.json()["ticket_id"] for r in tickets}
            assert len(ids) == TICKETS and elapsed <= 600 and chat.peak == USERS
            for answer, analysis in users:
                assert answer.status_code == analysis.status_code == 200
                assert answer.json()["chat_answer"] and answer.json()["amount"] == "100.00"
                assert analysis.json()["amount"] == "100.00" and analysis.json()["generation_mode"] == "rules_only"
            assert summary["chat"]["p95_ms"] <= 8_000 and summary["dispute"]["max_ms"] <= 30_000
            assert all(r.status_code == 200 and r.json() == dict(accepted=SAMPLES_PER_TRIP, duplicate=0, rejected=0)
                       for r in gps_results)

            assert urgent_response.status_code == 200
            safety_id = urgent_response.json()["ticket_id"]
            timing, = re.findall(r"S1 validation_ms=([\d.]+) durable_ms=([\d.]+) deadline_missed=False", caplog.text)
            ingress_to_validation, validation_to_commit = map(float, timing)
            assert 0 <= validation_to_commit <= ingress_to_validation + validation_to_commit <= 60_000
            assert (await rider.post("/reports", json=urgent, headers=urgent_headers)).json() == urgent_response.json()
            async with httpx.AsyncClient(transport=transport, base_url="https://test") as reviewer:
                await login(reviewer, "OP-01", passwords["OP-01"])
                assert (await reviewer.get(f"/tickets/{safety_id}")).status_code == 404
            with Session(engine) as db:
                durable = set(db.scalars(select(AuditEvent.ticket_id)
                              .where(AuditEvent.event == "report_received", AuditEvent.ticket_id.in_(ids))))
                assert durable == ids
                receipt = db.scalars(select(SafetyQueueItem)).one()
                assert receipt.ticket_id == safety_id and receipt.severity == "S1"
                assert receipt.validated_at <= receipt.queue_received_at <= receipt.queue_deadline
                assert receipt.human_acknowledged_at is None
                assert db.scalars(select(AuditEvent).where(AuditEvent.event == "s1_queued")).one().ticket_id == safety_id
                before_restart, live_lag = confirm_gps(db, trips[:-1])
                timings = {
                    stage: distribution(db.scalars(select(TraceEvent.duration_ms).where(
                        TraceEvent.stage == stage, TraceEvent.duration_ms.is_not(None),
                    )).all())
                    for stage in ("support_chat", "dispute_analysis")
                }
            print(json.dumps({"s1_ingress_to_validation_ms": ingress_to_validation,
                              "s1_validation_to_commit_ms": validation_to_commit,
                              "s1_ingress_to_commit_ms": round(ingress_to_validation + validation_to_commit, 3),
                              "gps_live_publication_lag": live_lag, "server_trace_ms": timings}, sort_keys=True))

            # Simulate interruption after durable acceptance and before publication.
            loader = Importer(engine)
            loader.load_links([trips[-1].trip_id])
            assert loader.ingest("points", batches[-1]) == dict(accepted=SAMPLES_PER_TRIP, duplicate=0, rejected=0)
            with Session(engine) as db:
                assert evidence(db, "points", trips[-1].trip_id)[1] == []

    restarted = create_app(database)
    async with restarted.router.lifespan_context(restarted):
        engine = restarted.state.engine
        with Session(engine) as db:
            versions, recovered_lag = confirm_gps(db, trips[-1:])
            all_versions, _ = confirm_gps(db, trips)
            assert all_versions == before_restart | versions
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=restarted), base_url="https://test") as client:
            for batch in batches:
                replay = await client.post("/events", headers=ingest_headers,
                                           json={"version": "v4", "source": "points", "records": batch})
                assert replay.status_code == 200
                assert replay.json() == dict(accepted=0, duplicate=SAMPLES_PER_TRIP, rejected=0)
        with Session(engine) as db:
            assert confirm_gps(db, trips)[0] == all_versions
    print(json.dumps({"gps_events_replayed": len(trips) * SAMPLES_PER_TRIP,
                      "gps_recovered_after_restart": SAMPLES_PER_TRIP, "gps_restart_lag": recovered_lag},
                     sort_keys=True))
