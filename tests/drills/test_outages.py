"""Local resilience drill with synthetic data and offline fault injection."""

import json
import logging
import re
from contextlib import asynccontextmanager
from datetime import datetime, timedelta
from time import monotonic

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import AuditEvent, SafetyQueueItem, SourceEvent
from app.routers.tickets import intake_reports
from app.services import generation
from app.services.evidence import policy_pdfs, search
from app.services.operations.ingest import Importer, drain, evidence
from app.settings import Settings
from app.tools import mcp_server
from scripts.datasets.operations_data import bengaluru

pytestmark = pytest.mark.anyio
CANARY = "private-outage-canary"


@pytest.fixture
def providers(monkeypatch):
    down = set()
    calls = []

    def dispatch(request):
        host = request.url.host
        facts = json.loads(json.loads(request.content)["messages"][1]["content"])["facts"]
        assert CANARY not in str(facts)
        if "category" in facts:
            # The background worker may screen the seeded ordinary ticket.
            assert generation.SafetyFacts.model_validate(facts).category == "ordinary"
            content = '{"decision":"clear"}'
        else:
            generation.FareFacts.model_validate(facts)
            calls.append(host)
            content = '{"note":"approval"}'
        if host in down:
            return httpx.Response(503, text=CANARY)
        return httpx.Response(200, json={
            "choices": [{"message": {"content": content}, "finish_reason": "stop"}],
            "usage": {"total_tokens": 40},
        })

    monkeypatch.setenv("OPENAI_API_KEY", "fixture-key")
    monkeypatch.setattr(search, "model_ready", lambda: False)
    settings = Settings(_env_file=None, openai_model="fixture-primary", local_slm_model="fixture-backup",
                        openai_session_budget_usd="1", openai_max_usd_per_million_tokens="10")
    monkeypatch.setattr(generation, "generator", generation.Generator(settings, httpx.MockTransport(dispatch)))
    return down, calls


async def test_model_outage_then_primary_recovery(access, sign_in, request_headers, providers, caplog):
    down, calls = providers
    client, _, _ = access
    await sign_in("OP-01")
    reports = []
    for unavailable in (["api.openai.com"], ["127.0.0.1"], []):
        if unavailable:
            down.update(unavailable)
        else:
            down.clear()
        response = await client.post("/tickets/TKT-101/analysis", headers=request_headers)
        assert response.status_code == 200 and CANARY not in response.text
        reports.append(response.json())

    assert [report["generation_mode"] for report in reports] == ["local_slm", "rules_only", "openai"]
    assert calls == ["api.openai.com", "127.0.0.1", "api.openai.com", "127.0.0.1", "api.openai.com"]
    assert reports[0]["generation_note"] == reports[2]["generation_note"]
    assert "generation_note" not in reports[1]
    assert "Local backup" in reports[0]["generation_notice"]
    assert "Showing rules-based findings" in reports[1]["generation_notice"]
    fields = ("recommendation", "amount", "evidence", "policy_clauses", "next_step")
    deterministic = [tuple(report[key] for key in fields) for report in reports]
    assert deterministic[0] == deterministic[1] == deterministic[2]
    assert reports[1]["amount"] == "100.00" and reports[1]["policy_clauses"]
    assert CANARY not in caplog.text


@pytest.mark.parametrize("models_down", [False, True], ids=["mcp-only", "combined"])
async def test_s1_during_mcp_outage(access, sign_in, request_headers, providers, models_down, monkeypatch, caplog):
    down, provider_calls = providers
    client, engine, _ = access
    if models_down:
        down.update(("api.openai.com", "127.0.0.1"))
    facts = generation.FareFacts(recommendation="refund", route_deviation=True)
    mcp_attempts = []

    @asynccontextmanager
    async def broken_mcp(*args, **kwargs):
        mcp_attempts.append(kwargs["task"])
        raise ConnectionError(CANARY)
        yield

    with monkeypatch.context() as fault:
        fault.setattr(mcp_server, "connect", broken_mcp)
        caplog.set_level(logging.INFO, logger=intake_reports.__name__)
        probe = await generation.generator.fare(facts, monotonic() + 2)
        assert probe.mode == ("rules_only" if models_down else "openai")
        assert provider_calls == (["api.openai.com", "127.0.0.1"] if models_down else ["api.openai.com"])
        provider_calls.clear()
        await sign_in("OP-01")
        response = await client.post("/reports", json={"fixture": "TKT-202"}, headers=request_headers)
        assert response.status_code == 200 and response.json()["ticket_id"] == "TKT-202"
        assert not mcp_attempts and not provider_calls
        engine.dispose()
        with Session(engine) as db:
            receipt = db.scalars(select(SafetyQueueItem)).one()
            baseline = receipt.validated_at, receipt.queue_received_at, receipt.queue_deadline
            validated, received, deadline = map(datetime.fromisoformat, baseline)
            assert validated <= received <= deadline == validated + timedelta(seconds=60)
            assert receipt.severity == "S1" and receipt.human_acknowledged_at is None
        assert (await client.post("/reports", json={"fixture": "TKT-202"},
                                  headers=request_headers)).json() == response.json()
        assert (await client.get("/tickets/TKT-202")).status_code == 404
        assert (await client.get("/safety")).status_code == 403
        await sign_in("ADM-01")
        unavailable = await client.get("/safety/TKT-202/guidance")
        assert unavailable.status_code == 503
        assert unavailable.json() == {"detail": "Safety guidance unavailable"}
        assert mcp_attempts == ["safety_review"]
        row, = (await client.get("/safety")).json()["items"]
        assert row["severity"] == "S1"
        assert not provider_calls

    down.clear()
    for _ in range(2):
        restored = await client.get("/safety/TKT-202/guidance")
        assert restored.status_code == 200
        assert restored.json()["classify_safety_report"] == {
            "severity": "S1", "reason": row["reason"], "queue_deadline": baseline[2],
        }
        assert restored.json()["get_safety_case_status"]["human_acknowledged_at"] is None
    with Session(engine) as db:
        item = db.scalars(select(SafetyQueueItem)).one()
        assert (item.validated_at, item.queue_received_at, item.queue_deadline) == baseline
        assert db.scalars(select(AuditEvent).where(AuditEvent.event == "s1_queued")).one().ticket_id == "TKT-202"
    timings, = re.findall(r"S1 validation_ms=([\d.]+) durable_ms=([\d.]+) deadline_missed=False", caplog.text)
    ingress_to_validation, validation_to_commit = map(float, timings)
    ingress_to_commit = ingress_to_validation + validation_to_commit
    assert 0 <= validation_to_commit <= ingress_to_commit <= 60_000
    assert CANARY not in caplog.text
    mode = "combined" if models_down else "mcp-only"
    print(f"{mode}: ingress_to_commit_ms={ingress_to_commit:.3f} "
          f"validation_to_commit_ms={validation_to_commit:.3f}")


async def test_vector_outage_then_reindex(access, sign_in, request_headers, monkeypatch, caplog):
    client, engine, _ = access
    await sign_in("OP-01")
    monkeypatch.setattr(search, "model_ready", lambda: True)
    monkeypatch.setattr(search, "model", lambda: lambda texts: [[1.0, 0.0] for _ in texts])
    path = policy_pdfs.index_path(engine.url.database)
    assert policy_pdfs.index_catalogue(path, policy_pdfs.CORPUS) == (13, 55)
    query = dict(city="Bengaluru", category="payment", event_at="2026-07-01T00:00:00Z",
                 query="UPI duplicate capture evidence")
    endpoint = "/policies/search"
    initial = await client.post(endpoint, json=query, headers=request_headers)
    assert initial.status_code == 200 and initial.json()["mode"] == "hybrid"

    def offline(*args):
        raise ConnectionError(CANARY)

    with monkeypatch.context() as fault:
        fault.setattr(search, "collection", offline)
        fallback = await client.post(endpoint, json=query, headers=request_headers)
        assert fallback.status_code == 200 and fallback.json()["mode"] == "bm25_only"
        assert fallback.json()["citations"][0]["clause_id"] == "RD-PAY-BLR-v1-02"
        denied = await client.post(endpoint, json={**query, "category": "safety"}, headers=request_headers)
        assert denied.status_code == 403 and "citations" not in denied.json()
    # Rebuild after losing a vector and reconcile a leftover, retired record.
    store = search.collection(path, search.POLICY_PDF_COLLECTION)
    original_ids = set(store.get(include=[])["ids"])
    citation_id = "RD-PAY-BLR-v1-02"
    missing = store.get(where={"clause_id": citation_id}, include=[])["ids"]
    assert len(missing) == 1
    store.delete(ids=missing)
    store.upsert(ids=["retired-drill-record"], embeddings=[[1.0, 0.0]], metadatas=[{"partition": "retired"}])
    assert policy_pdfs.index_catalogue(path, policy_pdfs.CORPUS) == (13, 55)
    assert set(store.get(include=[])["ids"]) == original_ids
    restored = await client.post(endpoint, json=query, headers=request_headers)
    assert restored.status_code == 200 and restored.json()["mode"] == "hybrid"
    original = {row["clause_id"]: row for row in initial.json()["citations"]}
    rebuilt = {row["clause_id"]: row for row in restored.json()["citations"]}
    assert citation_id in rebuilt and rebuilt == original
    denied = await client.post(endpoint, json={**query, "category": "safety"}, headers=request_headers)
    assert denied.status_code == 403
    assert CANARY not in fallback.text + caplog.text


async def test_gps_backlog_restart_and_replay(access):
    _, engine, _ = access
    trip = next(bengaluru())
    importer = Importer(engine, {"A": (12.95, 77.58), "B": (12.97, 77.59)})
    assert importer.ingest("trips", [trip.model_dump(mode="json")])["accepted"] == 1
    size = 151
    trace = dict(trip_id=trip.trip_id, interval_seconds=4, expected=size)
    assert importer.ingest("traces", [trace])["accepted"] == 1
    assert drain(engine) == 2
    points = [dict(trip_id=trip.trip_id, sequence=i, lat=12.95, lon=77.58,
                   occurred_at=(trip.pickup_time + timedelta(seconds=4 * i)).isoformat())
              for i in reversed(range(size))]
    assert importer.ingest("points", points) == dict(accepted=size, duplicate=0, rejected=0)
    engine.dispose()
    with Session(engine) as db:
        assert evidence(db, "points", trip.trip_id)[1] == []
    restarted = Importer(engine)
    restarted.load_links([trip.trip_id])
    assert drain(engine, size=17) == size
    with Session(engine) as db:
        version, rows = evidence(db, "points", trip.trip_id)
        assert [row["sequence"] for row in rows] == list(range(size))
        records = db.scalars(select(SourceEvent).where(
            SourceEvent.source == "points", SourceEvent.trip_id == trip.trip_id,
        )).all()
        lags = [(datetime.fromisoformat(row.processed_at) - datetime.fromisoformat(row.received_at))
                .total_seconds() * 1000 for row in records]
    assert len(lags) == size and min(lags) >= 0
    assert restarted.ingest("points", points) == dict(accepted=0, duplicate=size, rejected=0)
    assert drain(engine) == 0
    with Session(engine) as db:
        assert evidence(db, "points", trip.trip_id) == (version, rows)
    print(f"gps: accepted={size} published={size} duplicates_on_replay={size} max_publication_lag_ms={max(lags):.3f}")
