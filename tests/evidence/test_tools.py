"""Exercise the real in-memory MCP transport with disposable accounts."""

import pytest
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Account, Ticket, DriverReview, LoginSession, ToolAudit
from app.security.access import COOKIE, digest
from app.tools.mcp_server import connect

pytestmark = pytest.mark.anyio
SUPPORT = dict(agent="support", task="fare_dispute", ticket_id="TKT-101")


async def test_only_protected_reads(access, sign_in, caplog):
    client, engine, _ = access
    await sign_in()
    async with connect(engine, client.cookies[COOKIE], **SUPPORT) as (mcp, args):
        tools = (await mcp.list_tools()).tools
        assert {t.name for t in tools} == {"trip_summary", "route_summary", "fare_breakdown", "payment_status", "policy_search"}
        for tool in tools:
            assert tool.annotations.readOnlyHint and not tool.annotations.destructiveHint
            if tool.name == "policy_search":
                assert "trip_id" not in tool.inputSchema["properties"]
                assert (await mcp.call_tool(tool.name, args)).isError
            inputs = {k: args[k] for k in tool.inputSchema["required"]}
            result = await mcp.call_tool(tool.name, inputs)
            assert not result.isError and result.structuredContent
            assert "R-101" not in str(result) and "description" not in str(result)
        for change in ({"trip_id": "T-999"}, {"ticket_id": "TKT-202"}, {"evidence_version": "old"},
                       {"agent": "fraud"}, {"field": "secret-marker"}):
            result = await mcp.call_tool("route_summary", dict(args, **change))
            assert result.isError and "secret-marker" not in str(result)
        for name in ("approve", "execute", "refund", "suspend", "unmask", "driver_profile", "secret-marker"):
            assert (await mcp.call_tool(name, args)).isError
    assert "secret-marker" not in caplog.text
    with Session(engine) as db:
        flags = db.scalars(select(ToolAudit.allowed)).all()
        assert flags.count(True) == 5 and flags.count(False) == 13
        assert db.get(Ticket, "TKT-101").assigned_to == "OP-01"


@pytest.mark.parametrize("change", ["reassign", "restrict", "revoke", "expire"])
async def test_each_read_rechecks_live_access(access, sign_in, change):
    client, engine, _ = access
    await sign_in()
    cookie = client.cookies[COOKIE]
    async with connect(engine, cookie, **SUPPORT) as (mcp, args):
        assert not (await mcp.call_tool("trip_summary", args)).isError
        with Session(engine) as db, db.begin():
            if change == "reassign":
                db.get(Ticket, "TKT-101").assigned_to = "OP-02"
            elif change == "restrict":
                db.get(Ticket, "TKT-101").access_label = "safety"
            elif change == "expire":
                db.get(LoginSession, digest(cookie)).expires_at = 0
            else:
                db.get(Account, "OP-01").active = False
        assert (await mcp.call_tool("trip_summary", args)).isError


async def test_denied_session_and_wrong_specialist(access, sign_in, request_headers):
    client, engine, _ = access
    await sign_in()
    await client.post("/reports", headers=request_headers, json={"fixture": "TKT-202"})
    client.cookies.clear()
    with pytest.raises(HTTPException):
        async with connect(engine, "", **SUPPORT):
            pytest.fail("Missing session accepted")
    for user, options in [("OP-02", SUPPORT), ("D-100", SUPPORT), ("ADM-01", SUPPORT),
                          ("OP-01", dict(SUPPORT, agent="fraud")),
                          ("OP-01", dict(SUPPORT, ticket_id="TKT-202"))]:
        await sign_in(user)
        with pytest.raises(PermissionError):
            async with connect(engine, client.cookies[COOKIE], **options):
                pytest.fail("Invalid binding accepted")


async def test_fraud_delegation_is_route_only(access, sign_in):
    client, engine, _ = access
    await sign_in()
    cookie = client.cookies[COOKIE]
    async with connect(engine, cookie, **SUPPORT) as (support, args):
        async with connect(engine, cookie, agent="fraud", task="fraud_review",
                           ticket_id="TKT-101") as (fraud, request):
            assert {t.name for t in (await fraud.list_tools()).tools} == {
                "route_summary", "gps_consistency"}
            assert (await fraud.call_tool("gps_consistency", request)).structuredContent == {"implausible_legs": 0}
            assert (await support.call_tool("gps_consistency", args)).isError
            assert not (await fraud.call_tool("route_summary", request)).isError
            assert (await fraud.call_tool("payment_status", request)).isError
            assert not (await support.call_tool("payment_status", args)).isError


async def test_compliance_assignment_and_version(access, sign_in):
    client, engine, _ = access
    options = dict(agent="driver_compliance", task="licence_review", ticket_id="review-1")
    with Session(engine) as db, db.begin():
        db.add(DriverReview(id="review-1", assigned_to="ADM-01", driver_id="D-55120",
                            evidence_version="v1", document_count=2))
    await sign_in("ADM-01")
    with pytest.raises(PermissionError):
        async with connect(engine, client.cookies[COOKIE], **options):
            pytest.fail("Safety grant used for compliance")
    with Session(engine) as db, db.begin():
        admin = db.get(Account, "ADM-01")
        admin.grants.append("compliance")
    with Session(engine) as db:
        assert "compliance" in db.get(Account, "ADM-01").grants
    await sign_in("ADM-01")
    async with connect(engine, client.cookies[COOKIE], **options) as (mcp, args):
        assert "D-55120" not in str(args)
        assert (await mcp.call_tool("driver_profile", args)).structuredContent == {"document_count": 2}
        assert (await mcp.call_tool("driver_profile", dict(args, driver_id="D-999"))).isError
        with Session(engine) as db, db.begin():
            db.get(DriverReview, "review-1").evidence_version = "v2"
        assert (await mcp.call_tool("driver_profile", args)).isError


async def test_late_published_payment_invalidates_read(access, sign_in):
    from app.services.operations.ingest import Importer, drain
    from scripts.datasets.operations_data import bengaluru

    client, engine, _ = access
    await sign_in()
    importer = Importer(engine, {"A": (12.95, 77.58), "B": (12.97, 77.59)})
    trip = next(bengaluru())
    importer.ingest("trips", [trip.model_dump(mode="json")])
    case = dict(ticket_id="TKT-301", trip_id=trip.trip_id, type="fare_dispute", assigned_to="OP-01",
                description="Please review my fare.", access_label="support", evidence_version="v1")
    assert importer.ingest("disputes", [case])["accepted"] == 1
    drain(engine)
    options = dict(SUPPORT, ticket_id="TKT-301")
    async with connect(engine, client.cookies[COOKIE], **options) as (mcp, args):
        result = await mcp.call_tool("payment_status", args)
        assert result.structuredContent == {"events": [], "review_reason": "settlement_missing"}
        event = dict(event_id="evt", payment_id="private-payment", trip_id=trip.trip_id,
                     obligation="private-obligation", status="settled", amount="380.00",
                     currency="INR", occurred_at=trip.dropoff_time.isoformat())
        assert importer.ingest("payments", [event])["accepted"] == 1
        assert (await mcp.call_tool("payment_status", args)).structuredContent == result.structuredContent
        drain(engine)
        assert (await mcp.call_tool("payment_status", args)).isError
    async with connect(engine, client.cookies[COOKIE], **options) as (mcp, new_args):
        assert new_args["evidence_version"] != args["evidence_version"]
        result = await mcp.call_tool("payment_status", new_args)
        assert result.structuredContent == {
            "events": [{"amount": "380.00", "currency": "INR", "status": "settled"}],
            "review_reason": "refundable_balance_missing",
        }
        assert "private-" not in str(result)
