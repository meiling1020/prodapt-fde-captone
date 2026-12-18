"""Exercise the Support-to-Fraud boundary with a real local MCP session."""

import asyncio
import json
from contextlib import asynccontextmanager
from datetime import timedelta
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from langsmith import tracing_context
from langsmith.utils import tracing_is_enabled
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents import fraud
from app.routers.tickets import ticket_workbench
from app.security.access import COOKIE
from app.tools import mcp_server
from app.models import Account, GPSReview, SourceEvent, ToolAudit
from app.services.operations.ingest import Importer, drain
from scripts.datasets.operations_data import bengaluru

pytestmark = pytest.mark.anyio
ANALYSIS = "/tickets/TKT-301/analysis"


@pytest.fixture
async def jump(access, sign_in, request):
    client, engine, _ = access
    await sign_in()
    loader = Importer(engine, {"A": (12.95, 77.58), "B": (12.97, 77.59)})
    trip = next(bengaluru())
    plan = dict(trip_id=trip.trip_id, interval_seconds=60, expected=11,
                planned_metres=2200, planned_seconds=600)
    offsets = getattr(request, "param", {5: 13.25})
    points = [dict(trip_id=trip.trip_id, sequence=i, lon=77.58,
                   lat=offsets.get(i, 12.95 + i*.002),
                   occurred_at=(trip.pickup_time + timedelta(seconds=i*60)).isoformat())
              for i in range(11)]
    case = dict(ticket_id="TKT-301", trip_id=trip.trip_id, type="fare_dispute", assigned_to="OP-01",
                description="Check my fare private-marker", access_label="support", evidence_version="v1")
    for source, rows in (("trips", [trip.model_dump(mode="json")]), ("traces", [plan]),
                         ("points", points), ("disputes", [case])):
        assert loader.ingest(source, rows)["accepted"] == len(rows)
    drain(engine)
    return client, engine


async def test_jump_links_request_finding_and_review(jump, request_headers, caplog):
    client, engine = jump
    with patch.object(mcp_server, "reconstruct", wraps=mcp_server.reconstruct) as measure:
        result = (await client.post(ANALYSIS, headers=request_headers)).json()
        assert measure.call_count == 1
    assert result["recommendation"] == "needs_review" and "amount" not in result
    assert "conflicts with both neighbours" in result["explanation"]
    assert result["trip_map"] == {"pickup_zone": "A", "dropoff_zone": "B"}
    assert result["gps_review"] == dict(reliability="uncertain", uncertainty="unexplained_jump",
                                        pattern="isolated_spike", evidence=["route_summary", "gps_consistency"])
    with Session(engine) as db:
        trace, = db.scalars(select(GPSReview)).all()
        assert trace.ticket_id == trace.request["ticket_id"] == result["ticket_id"] == "TKT-301"
        assert trace.request["trip_id"] == "T-301" and trace.request["reason"] == "gps_jump"
        assert trace.request["evidence_version"] and trace.actor_id == "OP-01"
        assert trace.finding == result["gps_review"] and trace.disposition == "needs_review"
        assert db.scalars(select(ToolAudit.tool).order_by(ToolAudit.id)).all() == [
            "route_summary", "route_summary", "gps_consistency"]
        output = json.dumps([result, trace.request, trace.finding]) + caplog.text
        assert not any(marker in output for marker in ("private-marker", "77.58", "13.25", "R-301", "D-301"))


async def test_route_reuse_stops_at_evidence_change(jump):
    client, engine = jump
    routes = {}

    def investigation():
        return mcp_server.connect(engine, client.cookies[COOKIE], agent="fraud",
                                  task="fraud_review", ticket_id="TKT-301", routes=routes)

    with patch.object(mcp_server, "reconstruct", wraps=mcp_server.reconstruct) as measure:
        async with investigation() as (tools, args):
            summary = await tools.call_tool("route_summary", args)
            assert not {"implausible_legs", "jump_pattern", "pattern"}.intersection(summary.structuredContent)
            check = await tools.call_tool("gps_consistency", args)
            assert check.structuredContent == {"implausible_legs": 2, "pattern": "isolated_spike"}
            assert measure.call_count == 1
            with Session(engine) as db, db.begin():
                db.get(SourceEvent, ("traces", "T-301")).fingerprint = "revision"
            assert (await tools.call_tool("gps_consistency", args)).isError
        async with investigation() as (tools, args):
            assert not (await tools.call_tool("route_summary", args)).isError
            assert measure.call_count == 2


async def test_longer_route_alone_does_not_delegate(access, sign_in, request_headers):
    client, engine, _ = access
    await sign_in()
    result = (await client.post("/tickets/TKT-101/analysis", headers=request_headers)).json()
    assert result["route_deviation"] and result["amount"] == "100.00" and "gps_review" not in result
    with Session(engine) as db:
        assert not db.scalar(select(GPSReview))
        assert "gps_consistency" not in db.scalars(select(ToolAudit.tool)).all()


@pytest.mark.parametrize("change, status", [("revoked", 401), ("evidence", 409)])
async def test_support_rechecks_after_fare_analysis(access, sign_in, request_headers, monkeypatch, change, status):
    client, engine, _ = access
    await sign_in()

    investigate = ticket_workbench.investigate

    async def change_after_analysis(*args, **kwargs):
        result = await investigate(*args, **kwargs)
        with Session(engine) as db, db.begin():
            if change == "revoked":
                db.get(Account, "OP-01").active = False
            else:
                db.get(SourceEvent, ("traces", "T-101")).fingerprint = "new-version"
        return result

    monkeypatch.setattr(ticket_workbench, "investigate", change_after_analysis)
    response = await client.post("/tickets/TKT-101/analysis", headers=request_headers)
    assert response.status_code == status


async def test_graph_keeps_parallel_ticket_runs_separate(jump, request_headers, monkeypatch):
    client, engine = jump
    investigate = fraud.investigate
    handed_off = []

    async def check_context(tools, request):
        # Even when the caller has tracing enabled locally, the pilot records its own audit.
        assert tracing_is_enabled() is False
        handed_off.append(request.ticket_id)
        return await investigate(tools, request)

    monkeypatch.setattr(fraud, "investigate", check_context)
    with tracing_context(enabled="local"):
        ordinary, anomalous = await asyncio.gather(
            client.post("/tickets/TKT-101/analysis", headers=request_headers),
            client.post(ANALYSIS, headers=request_headers),
        )
    assert ordinary.status_code == anomalous.status_code == 200
    assert ordinary.json()["ticket_id"] == "TKT-101" and ordinary.json()["amount"] == "100.00"
    assert "gps_review" not in ordinary.json()
    assert anomalous.json()["ticket_id"] == "TKT-301" and "amount" not in anomalous.json()
    assert anomalous.json()["gps_review"]["uncertainty"] == "unexplained_jump"
    assert handed_off == ["TKT-301"]
    with Session(engine) as db:
        assert db.scalars(select(GPSReview.ticket_id)).all() == ["TKT-301"]


@pytest.mark.parametrize("failure", ["ticket_id", "trip_id", "evidence_version", "late", "revoked",
                                     "unavailable", "timeout", "inconclusive"])
async def test_untrusted_or_unavailable_result(jump, request_headers, monkeypatch, failure):
    client, engine = jump

    async def respond(tools, request):
        if failure == "timeout":
            raise TimeoutError("private-marker")
        if failure == "unavailable":
            return None
        if failure in ("late", "revoked"):
            # Evidence or authority changes while Fraud is working.
            with Session(engine) as db, db.begin():
                if failure == "late":
                    db.get(SourceEvent, ("traces", "T-301")).fingerprint = "revision"
                else:
                    db.get(Account, "OP-01").active = False
        elif failure == "inconclusive":
            return fraud.GPSFinding(request=request, uncertainty="inconclusive")
        else:
            request = request.model_copy(update={failure: "private-marker"})
        return fraud.GPSFinding(request=request, uncertainty="unexplained_jump", pattern="isolated_spike")

    monkeypatch.setattr(fraud, "investigate", respond)
    result = (await client.post(ANALYSIS, headers=request_headers)).json()
    assert result["recommendation"] == "needs_review" and "amount" not in result
    assert "private-marker" not in json.dumps(result)
    if failure in ("late", "revoked"):
        assert "trip_map" not in result
    with Session(engine) as db:
        trace = db.scalar(select(GPSReview))
        if failure == "revoked":
            assert not trace and "gps_review" not in result
            return
        expected = {"late": "stale", "timeout": "unavailable", "unavailable": "unavailable",
                    "inconclusive": "inconclusive"}.get(failure, "rejected")
        assert trace.finding["uncertainty"] == expected
        assert "pattern" not in trace.finding and "pattern" not in result["gps_review"]
        assert "private-marker" not in json.dumps([trace.finding, trace.request])
        if failure != "inconclusive":
            assert trace.finding["evidence"] == []


@pytest.mark.parametrize("jump,pattern", [
    ({3: 13.25, 7: 13.26}, "separate_jumps"),
    ({5: 13.25, 6: 13.26}, "separate_jumps"),
    ({5: 13.25, 6: 13.50}, None),  # Three consecutive implausible legs.
    ({10: 13.25}, None),  # No following observation to check the endpoint.
], indirect=["jump"])
async def test_jump_patterns_preserve_manual_review(jump, pattern, request_headers):
    client, engine = jump
    result = (await client.post(ANALYSIS, headers=request_headers)).json()
    assert result["recommendation"] == "needs_review" and "amount" not in result
    assert result["gps_review"]["uncertainty"] == "unexplained_jump"
    assert result["gps_review"].get("pattern") == pattern
    if pattern:
        assert "Plausible movement separates" in result["explanation"]
        assert "cause is unknown" in result["explanation"]
    with Session(engine) as db:
        review, = db.scalars(select(GPSReview)).all()
        assert review.finding == result["gps_review"]
        assert "13.25" not in json.dumps([result, review.finding])


@pytest.mark.parametrize("legs,pattern", [
    (1, "isolated_spike"), (3, "isolated_spike"), (1, "separate_jumps"),
    (2, "private-marker"), (True, None), ("2", None),
])
async def test_inconsistent_pattern_is_discarded(legs, pattern):
    request = fraud.GPSRequest(ticket_id="TKT-301", trip_id="T-301", evidence_version="v1")

    async def call_tool(name, args):
        payload = ({"gps_jump": True} if name == "route_summary"
                   else {"implausible_legs": legs, "pattern": pattern})
        return SimpleNamespace(isError=False, structuredContent=payload)

    @asynccontextmanager
    async def tools():
        yield SimpleNamespace(call_tool=call_tool), request.model_dump(exclude={"reason"})

    finding = await fraud.investigate(tools(), request)
    assert finding.uncertainty == "inconclusive" and finding.pattern is None


async def test_ordinary_route_question_delegates_only_on_verified_jump(jump, request_headers, monkeypatch):
    from app.services import generation

    client, engine = jump

    async def route(facts, deadline):
        assert "route" in facts.choices and "fraud" not in facts.choices
        return generation.Guidance("local_slm", "route")

    monkeypatch.setattr(generation.generator, "route", route)
    for ref in ("TKT-101", "TKT-301"):
        result = await client.post("/ridedesk/chat", headers=request_headers, json={
            "record_id": ref, "question": "Did the driver take a longer route?"})
        assert result.json()["specialist"] == "support"
        assert result.json().get("handoff") == ("fraud" if ref == "TKT-301" else None)
    with Session(engine) as db:
        assert db.scalars(select(GPSReview.ticket_id)).all() == ["TKT-301"]


async def test_chat_jump_without_fraud_graph_has_no_indicator(jump, request_headers, monkeypatch):
    client, _ = jump

    async def unavailable(tools, request):
        raise RuntimeError("Graph unavailable")

    monkeypatch.setattr(fraud, "investigate", unavailable)
    response = await client.post("/ridedesk/chat", headers=request_headers, json={
        "record_id": "TKT-301", "question": "Did the trip take a detour?"})
    assert response.status_code == 200
    assert "GPS jump" in response.json()["answer"]
    assert "handoff" not in response.json()


@pytest.mark.parametrize(("question", "selected"), [
    ("this is a fraud", "open_safety"),
    ("this is a fraud", "assignment"),
    ("Could the driver have manipulated the GPS?", "route"),
    ("Could these readings have been falsified?", "gps_review"),
    ("Is the fare fraudulent?", ""),
])
async def test_fare_concern_requests_real_fraud_review(jump, request_headers, monkeypatch, question, selected):
    from app.services import generation

    client, engine = jump

    async def route(facts, deadline):
        assert "gps_review" in facts.choices
        return generation.Guidance("local_slm", selected)

    monkeypatch.setattr(generation.generator, "route", route)
    for ref, expected in [("TKT-101", "no implausible jumps"), ("TKT-301", "GPS jump makes")]:
        response = await client.post("/ridedesk/chat", headers=request_headers, json={
            "record_id": ref, "question": question})
        assert response.status_code == 200
        result = response.json()
        assert result.get("handoff") == "fraud" and expected in result["answer"]
        assert "cannot establish fraud" in result["answer"]
        assert result["evidence"] == ["route_summary", "gps_consistency"]
    with Session(engine) as db:
        reviews = db.scalars(select(GPSReview).order_by(GPSReview.ticket_id)).all()
        assert [r.finding["uncertainty"] for r in reviews] == ["no_jump", "unexplained_jump"]
        assert all(r.request["reason"] == "fare_concern" for r in reviews)
