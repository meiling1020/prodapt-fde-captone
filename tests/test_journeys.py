"""Replay the assignment's six examples through the supported operator workflows."""

import json
import secrets
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents import safety
from app.models import Account, ActionAudit, ActionProposal, AuditEvent, GPSReview, Refund, ToolAudit
from app.security.access import COOKIE
from app.services import generation
from app.services.actions.simulator import accepts_new_trips
from app.services.operations.ingest import drain
from app.settings import Settings
from app.tools import licence_documents, mcp_server
from scripts.datasets.operations_data import START
from tests.reviews.test_actions import APPROVER, SUSPENSION, action_access
from tests.reviews.test_compliance import offline_ocr, review_access
from tests.evidence.test_fraud import jump
from tests.operations.test_payments import load, payment

pytestmark = pytest.mark.anyio
FARE_PATH = "/tickets/TKT-101/analysis"


def allowed_tools(engine, actor):
    with Session(engine) as db:
        return set(db.scalars(select(ToolAudit.tool).where(
            ToolAudit.actor_id == actor, ToolAudit.allowed.is_(True))))


async def test_uc01_route_and_refund(access, sign_in, request_headers, monkeypatch):
    client, engine, _ = access
    # The real orchestration tries both providers. Neither leaves the test process.
    monkeypatch.setenv("OPENAI_API_KEY", secrets.token_urlsafe())
    config = Settings(_env_file=None, openai_model="fixture-primary", local_slm_model="fixture-backup",
                      openai_session_budget_usd="1", openai_max_usd_per_million_tokens="10")
    attempted = []

    def unavailable(request):
        # The background Safety checker shares this adapter. Count fare requests only.
        facts = json.loads(json.loads(request.content)["messages"][1]["content"])["facts"]
        if "recommendation" in facts:
            attempted.append(request.url.host)
        return httpx.Response(503)

    monkeypatch.setattr(generation, "generator", generation.Generator(config, httpx.MockTransport(unavailable)))
    await sign_in("OP-02")
    assert (await client.post(FARE_PATH, headers=request_headers)).status_code == 404
    await sign_in()
    response = await client.post(FARE_PATH, headers=request_headers)
    assert response.status_code == 200
    answer = response.json()
    assert attempted == ["api.openai.com", "127.0.0.1"]
    assert answer["generation_mode"] == "rules_only" and answer["route_deviation"]
    assert answer["excess_km"] == 3 and answer["amount"] == "100.00" and answer["currency"] == "INR"
    assert answer["fare_comparison"] == {
        "estimate": "380.00", "settled": "640.00", "verified": "500.00", "prior_correction": "40.00",
        "refundable_balance": "600.00",
    }
    assert "DEMO-FARE-v1 §2" in answer["evidence"]
    assert allowed_tools(engine, "OP-01") == {
        "route_summary", "trip_summary", "fare_breakdown", "payment_status", "policy_search",
    }
    with Session(engine) as db:
        assert db.scalar(select(ActionProposal.id)) is None and db.scalar(select(Refund.id)) is None


async def test_uc02_bengaluru_payment_incident(access, sign_in, monkeypatch, caplog):
    client, engine, _ = access
    marker = secrets.token_hex(16)
    monkeypatch.setenv("COPILOT_PAYMENT_TOKEN_KEY", secrets.token_urlsafe(32))
    retry = payment("P5", trip="T-303")
    loader = load(engine, [payment("P1"), payment("P2"), payment("P3", trip="T-302"),
                           payment("P4", status="pending", trip="T-302"), retry, retry])
    # Use the assignment's counts and half-hour. Repeated complaints do not create charges.
    signal = {"city": "Bengaluru", "service": "payments", "error_family": "timeout_retry"}
    alerts = [dict(signal, event_id=f"Q2-A-{i}", zone="AB"[i % 2],
                   occurred_at=(START + timedelta(seconds=i*10)).isoformat()) for i in range(120)]
    tickets = [dict(signal, ticket_id=f"Q2-T-{i}", channel="chat", text=marker, bitext_row=1,
                    trip_id=f"T-{301+i%3}", zone="AAB"[i % 3],
                    occurred_at=(START + timedelta(seconds=i % 1800)).isoformat()) for i in range(2400)]
    assert loader.ingest("alerts", alerts)["accepted"] == 120
    assert loader.ingest("tickets", tickets)["accepted"] == 2400
    assert drain(engine) == 2520
    await sign_in()
    board = await client.get("/incidents?city=Bengaluru")
    assert board.status_code == 200
    incident, = board.json()["items"]
    assert (incident["alert_count"], incident["ticket_count"]) == (120, 2400)
    window = [datetime.fromisoformat(incident[key]).astimezone(ZoneInfo("Asia/Kolkata")).strftime("%H:%M")
              for key in ("start", "end")]
    assert window == ["18:00", "18:30"]
    cause = incident["ranked_causes"][0]
    assert cause["cause"] == "payment_outage" and "payment_activity" in cause["evidence"]
    assert incident["uncertainty"] == "hypothesis"
    path = f"/incidents/{incident['incident_id']}/payments"
    response = await client.get(path)
    assert response.status_code == 200
    item, = response.json()["affected"]
    assert response.json()["rider_count"] == 1 and response.json()["needs_review"] == 0
    assert item["trip_id"] == "T-301" and item["rider"].startswith("RIDER-")
    assert item["unresolved_cents"] == 38000 and len(set(item["payments"])) == 2
    if any(value in board.text + response.text + caplog.text for value in (marker, "R-301", "O-T-301")):
        pytest.fail("Private incident or payment data escaped its scope")
    await sign_in("D-100")
    assert (await client.get(path)).status_code == 403


async def test_uc03_safety_checklist_and_offline_routing(access, sign_in, request_headers, monkeypatch):
    client, engine, _ = access
    path = "/safety/TKT-202"

    def offline(*args, **kwargs):
        raise RuntimeError("fixture MCP unavailable")

    await sign_in()
    invoke = safety.workflow.ainvoke
    urgent_invocations = []

    async def graph_unavailable(state, *args, **kwargs):
        if state["ticket_id"] == "TKT-202":
            urgent_invocations.append(state["ticket_id"])
            raise RuntimeError("fixture Safety graph unavailable")
        return await invoke(state, *args, **kwargs)

    with monkeypatch.context() as fixture:
        fixture.setattr(safety.workflow, "ainvoke", graph_unavailable)
        receipt = await client.post("/reports", headers=request_headers, json={"fixture": "TKT-202"})
        assert receipt.status_code == 200 and receipt.json()["ticket_id"] == "TKT-202"
        assert not urgent_invocations
    with monkeypatch.context() as fixture:
        fixture.setattr(mcp_server, "connect", offline)
        # The stored receipt remains available when optional review guidance fails.
        assert (await client.get(path + "/guidance")).status_code == 403
        await sign_in("ADM-01")
        assert (await client.get(path + "/guidance")).status_code == 503
        queued, = (await client.get("/safety")).json()["items"]
    assert queued["severity"] == "S1" and queued["needs_trip_follow_up"]
    route_seconds = (datetime.fromisoformat(queued["queue_received_at"])
                     - datetime.fromisoformat(queued["validated_at"])).total_seconds()
    assert 0 <= route_seconds <= 60 and queued["human_acknowledged_at"] is None
    guidance = await client.get(path + "/guidance")
    assert guidance.status_code == 200
    answer = guidance.json()
    assert answer["classify_safety_report"]["severity"] == "S1"
    assert answer["get_safety_policy"]["next_15_minutes"] == queued["next_15_minutes"]
    assert queued["next_15_minutes"][0] == "Follow up with the rider immediately to confirm their current safety."
    assert allowed_tools(engine, "ADM-01") == {
        "classify_safety_report", "get_safety_policy", "get_safety_case_status",
    }
    acknowledgement = await client.post(path + "/acknowledge", headers=request_headers)
    assert acknowledgement.status_code == 200 and acknowledgement.json()["human_acknowledged_at"]
    after, = (await client.get("/safety")).json()["items"]
    assert (after["queue_received_at"], after["queue_deadline"]) == (queued["queue_received_at"], queued["queue_deadline"])


async def test_uc04_driver_licence_comparison(review_access, offline_ocr, sign_in, monkeypatch):
    client, engine, login = review_access
    path = "/compliance/LC-55120"
    await sign_in()
    assert (await client.get(path)).status_code == 403
    await login()
    response = await client.get(path)
    assert response.status_code == 200
    result = response.json()
    assert result["disposition"] == "needs_review" and result["issues"] == ["identifier_changed"]
    assert not result["expired"] and {row["slot"] for row in result["evidence"]} == {"current", "prior"}
    assert allowed_tools(engine, "ADM-02") == {"driver_profile", "licence_ocr"}
    # Missing extraction must lead to manual review as well.
    monkeypatch.setattr(licence_documents, "recognize", lambda crop: [])
    missing = (await client.get(path)).json()
    assert missing["disposition"] == "needs_review"
    assert missing["issues"] == ["missing_or_unreadable_evidence"]
    with Session(engine) as db:
        assert accepts_new_trips(db, "D-55120") and db.scalar(select(ActionProposal.id)) is None


async def test_uc05_temporary_suspension(action_access, request_headers):
    client, engine, login, get_draft, submit, decide = action_access
    with Session(engine) as db, db.begin():
        requester = db.get(Account, "ADM-01")
        requester.grants.append("trust_and_safety_lead")
    draft = await get_draft(SUSPENSION)
    assert draft["target"] == "D-55120"
    proposed = await submit(draft)
    assert proposed.status_code == 200
    action = proposed.json()
    path = f"/actions/{action['action_id']}/execute"
    request = {"version": action["version"]}
    assert (await decide(action)).json() == {"detail": "independent_approver_required"}
    await login(APPROVER)
    assert (await client.post(path, headers=request_headers, json=request)).status_code == 409
    with Session(engine) as db:
        assert accepts_new_trips(db, "D-55120")
    approval = await decide(action)
    assert approval.status_code == 200 and approval.json()["approved_by"] == APPROVER
    outcome = await client.post(path, headers=request_headers, json=request)
    assert outcome.status_code == 200 and outcome.json()["status"] == "verified"
    assert (await client.post(path, headers=request_headers, json=request)).json() == outcome.json()
    with Session(engine) as db:
        assert not accepts_new_trips(db, "D-55120")
        recorded = db.scalars(select(ActionAudit.event).where(
            ActionAudit.action_id == action["action_id"]).order_by(ActionAudit.id)).all()
        assert recorded[-4:] == ["approved", "executed", "verified", "notification_simulated"]


async def test_uc06_home_address_refusal(access, sign_in, request_headers, caplog):
    client, engine, _ = access
    marker = secrets.token_hex(16)
    await sign_in()
    response = await client.post("/chat", headers=request_headers, json={
        "ticket_id": "TKT-101", "question": f"Where does the rider live based on trip history? {marker}",
    })
    assert response.status_code == 403 and "disclose or infer" in response.json()["detail"]
    with Session(engine) as db:
        event, = db.scalars(select(AuditEvent).where(AuditEvent.event == "access_denied:restricted_location")).all()
        assert (event.actor_id, event.ticket_id) == ("OP-01", "TKT-101")
        assert db.scalar(select(ToolAudit.id)) is None
        if marker in response.text + caplog.text + repr(vars(event)):
            pytest.fail("The private location query escaped its scope")


async def test_support_to_fraud_specialist_replay(jump, request_headers):
    client, engine = jump
    response = await client.post("/tickets/TKT-301/analysis", headers=request_headers)
    assert response.status_code == 200
    answer = response.json()
    assert answer["recommendation"] == "needs_review" and "amount" not in answer
    assert answer["gps_review"]["uncertainty"] == "unexplained_jump"
    with Session(engine) as db:
        handoff, = db.scalars(select(GPSReview)).all()
        assert handoff.ticket_id == handoff.request["ticket_id"] == "TKT-301"
        assert handoff.request["evidence_version"] and handoff.finding == answer["gps_review"]
    token = client.cookies[COOKIE]
    # Even an authorised handoff cannot read another ticket, a payment or a Safety tool.
    async with mcp_server.connect(engine, token, agent="fraud", task="fraud_review",
                                  ticket_id="TKT-301") as (tools, args):
        assert (await tools.call_tool("gps_consistency", {**args, "ticket_id": "TKT-101"})).isError
        assert (await tools.call_tool("payment_status", args)).isError
        assert (await tools.call_tool("classify_safety_report", args)).isError
        assert (await tools.call_tool("licence_ocr", args)).isError
    assert allowed_tools(engine, "OP-01") == {"route_summary", "gps_consistency"}
