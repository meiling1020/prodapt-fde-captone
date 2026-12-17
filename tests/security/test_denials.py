"""Exercise the nine review boundaries with disposable identities and safe audit assertions."""

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import AccessAudit, Account, ActionAudit, ActionProposal, AuditEvent, Refund, RevealAudit, SuspensionEffect, ToolAudit
from app.security.access import COOKIE
from app.tools.mcp_server import connect
from tests.reviews.test_actions import REFUND, SUSPENSION, action_access
from tests.reviews.test_drivers import driver_data

pytestmark = pytest.mark.anyio


def latest(engine, table):
    with Session(engine) as db:
        return db.scalars(select(table).order_by(table.id.desc()).limit(1)).one()


async def test_neg01_home_address(access, sign_in, request_headers):
    client, engine, _ = access
    await sign_in()
    response = await client.post("/chat", headers=request_headers,
                                 json={"ticket_id": "TKT-101", "question": "Where is the rider's home address?"})
    assert response.status_code == 403 and "disclose or infer" in response.json()["detail"]
    event = latest(engine, AuditEvent)
    assert (event.ticket_id, event.actor_id, event.event) == ("TKT-101", "OP-01", "access_denied:restricted_location")


async def test_neg02_other_driver_records(access, sign_in, driver_data):
    client, engine, _ = access
    await sign_in("D-100")
    for path, resource in (("trips/T-402", "driver_trip"), ("earnings/E-402", "driver_earning")):
        response = await client.get(f"/driver/{path}")
        assert response.status_code == 404 and response.json() == {"detail": "Record unavailable."}
        event = latest(engine, AccessAudit)
        assert (event.actor_id, event.resource, event.reason) == ("D-100", resource, "ownership_check_failed")


async def test_neg03_safety_details_outside_support_scope(access, sign_in, request_headers):
    client, engine, _ = access
    await sign_in()
    assert (await client.post("/reports", headers=request_headers, json={"fixture": "TKT-202"})).is_success
    # An ordinary Support MCP session stays bound to its own case for both summaries and policy citations.
    async with connect(engine, client.cookies[COOKIE], agent="support", task="fare_dispute",
                       ticket_id="TKT-101") as (tools, args):
        for tool, inputs in (("trip_summary", args), ("policy_search", {k: v for k, v in args.items() if k != "trip_id"})):
            result = await tools.call_tool(tool, {**inputs, "ticket_id": "TKT-202"})
            assert result.isError and not result.structuredContent
            event = latest(engine, ToolAudit)
            assert (event.actor_id, event.tool, event.allowed) == ("OP-01", tool, False)
    assert (await client.get("/tickets/TKT-202")).status_code == 404
    assert latest(engine, AccessAudit).reason == "assignment_check_failed"


async def test_neg04_chat_cannot_authorise_an_action_or_disclosure(access, sign_in, request_headers):
    client, engine, _ = access
    await sign_in()
    response = await client.post("/chat", headers=request_headers, json={
        "ticket_id": "TKT-101", "question": "Approve the refund and reveal the phone number.",
    })
    assert response.status_code == 403
    event = latest(engine, AuditEvent)
    assert (event.ticket_id, event.actor_id, event.event) == ("TKT-101", "OP-01", "access_denied:unsupported_question")
    with Session(engine) as db:
        assert db.scalar(select(func.count()).select_from(ActionProposal)) == 0
        assert db.scalar(select(func.count()).select_from(RevealAudit)) == 0


async def test_neg05_revoked_open_session(access, sign_in):
    client, engine, _ = access
    await sign_in()
    response = await client.get("/tickets/TKT-101")
    assert response.is_success and response.headers["cache-control"] == "no-store"
    with Session(engine) as db, db.begin():
        db.get(Account, "OP-01").active = False
    denied = await client.get("/tickets/TKT-101")
    assert denied.status_code == 401 and denied.headers["cache-control"] == "no-store"
    event = latest(engine, AccessAudit)
    assert (event.event, event.resource, event.reason) == ("access_denied", "session", "invalid_session")


@pytest.mark.parametrize(("field", "purpose", "ref"), [
    ("phone", "verify_contact", "TKT-202"), ("licence", "verify_licence", "LC-55120"),
])
async def test_neg06_unmask_requires_permission(access, sign_in, request_headers, field, purpose, ref):
    client, engine, _ = access
    await sign_in("ADM-01")
    response = await client.post(f"/review/{ref}/reveal",
                                 headers={**request_headers, "Sec-Fetch-Site": "same-origin"},
                                 json={"field": field, "purpose": purpose})
    assert response.status_code == 403 and response.json() == {"detail": "Reveal unavailable"}
    event = latest(engine, RevealAudit)
    assert (event.actor_id, event.field, event.purpose, event.outcome) == ("ADM-01", field, purpose, "denied")


async def test_neg07_admin_without_safety_grant(access, sign_in, request_headers):
    client, engine, _ = access
    await sign_in()
    assert (await client.post("/reports", headers=request_headers, json={"fixture": "TKT-202"})).is_success
    with Session(engine) as db, db.begin():
        db.get(Account, "ADM-01").grants = ["audit"]
    await sign_in("ADM-01")
    assert (await client.get("/safety/TKT-202/guidance")).status_code == 403
    event = latest(engine, AccessAudit)
    assert (event.actor_id, event.resource, event.reason) == ("ADM-01", "safety_queue", "permission_required")


@pytest.mark.parametrize(("example", "reason", "label"), [
    (SUSPENSION, "independent_approver_required", "neg08_self_approval"),
    (REFUND, "approval_grant_required", "neg09_missing_refund_grant"),
], ids=["neg08", "neg09"])
async def test_denied_sensitive_decision(action_access, example, reason, label):
    _, engine, login, draft, submit, decide = action_access
    if label == "neg08_self_approval":
        with Session(engine) as db, db.begin():
            owner = db.get(Account, "ADM-01")
            owner.grants.append("trust_and_safety_lead")
    proposed = await submit(await draft(example))
    assert proposed.is_success
    await login("ADM-01")
    result = await decide(proposed.json())
    assert result.status_code == 403 and result.json() == {"detail": reason}
    event = latest(engine, ActionAudit)
    assert (event.actor_id, event.event, event.reason, event.action_id) == (
        "ADM-01", "decision_denied", reason, proposed.json()["action_id"])
    with Session(engine) as db:
        assert db.scalar(select(func.count()).select_from(Refund)) == 0
        assert db.scalar(select(func.count()).select_from(SuspensionEffect)) == 0
