"""Check proposed actions using real sign-in and isolated SQLite fixtures."""

import asyncio
import json
import secrets

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Account, ActionAudit, ActionProposal, Ticket, Role, SourceEvent, SuspensionReview
from app.security.access import PASSWORDS
from app.seeds.demo import seed_suspension
from app.services import generation
from app.services.actions.approvals import APPROVAL_GRANTS
from app.services.operations.ingest import Importer
from app.settings import Settings

pytestmark = pytest.mark.anyio

REFUND = ("TKT-101", "refund", "OP-01")
APPROVER = "ADM-03"
SUSPENSION = ("TKT-302", "deactivate_driver", "ADM-01")


@pytest.fixture
async def action_access(access, sign_in, request_headers):
    client, engine, _ = access
    approver_password = secrets.token_urlsafe()
    with Session(engine) as db, db.begin():
        db.add(Account(id=APPROVER, role=Role.ADMIN, grants=list(APPROVAL_GRANTS.values()),
                       password_hash=PASSWORDS.hash(approver_password)))
        seed_suspension(db)
        db.flush()
        seed_suspension(db)
        refund_only = secrets.token_urlsafe()
        db.add(Account(id="ADM-04", role=Role.ADMIN, grants=["refund_approval"],
                       password_hash=PASSWORDS.hash(refund_only)))
    async def login(who):
        if who in (APPROVER, "ADM-04"):
            response = await client.post("/auth/login", headers=request_headers,
                                         json={"account_id": who, "password": (
                                             approver_password if who == APPROVER else refund_only)})
            assert response.status_code == 200
        else:
            await sign_in(who)

    async def get_draft(example):
        ticket_id, action_type, who = example
        await login(who)
        result = await client.get(f"/actions/draft/{ticket_id}", params={"action_type": action_type})
        assert result.status_code == 200
        return result.json()

    async def submit(fields):
        return await client.post("/actions", json=fields, headers=request_headers)

    async def decide(action, *, approve=True, version=None):
        return await client.post(f"/actions/{action['action_id']}/decision",
                                 headers=request_headers, json={
                                     "version": version if version is not None else action["version"],
                                     "decision": "approve" if approve else "reject",
                                     "reason": "evidence_and_policy_verified" if approve else "evidence_insufficient",
                                 })

    return client, engine, login, get_draft, submit, decide


async def test_refund_traces_link_published_evidence_to_the_verified_action(
    action_access, request_headers, monkeypatch, caplog,
):
    client, engine, login, get_draft, submit, decide = action_access
    fixture_marker = "private-trace-canary"
    ingest_token = secrets.token_urlsafe(32)
    monkeypatch.setenv("COPILOT_INGEST_TOKEN", ingest_token)
    monkeypatch.setenv("OPENAI_API_KEY", "fixture-trace-key")
    def model_response(request):
        payload = json.loads(request.content)
        context = json.loads(payload["messages"][1]["content"])
        assert "credit" not in str(context.get("steps", {}))
        output = ('{"opening":1,"step":1}'
                  if "bitext_style_cues" in context else '{"note":"approval"}')
        return httpx.Response(200, json={
            "choices": [{"message": {"content": output}, "finish_reason": "stop"}],
            "usage": {"total_tokens": 57},
        })

    model = generation.Generator(Settings(
        _env_file=None, openai_model="fixture", openai_session_budget_usd="1",
        openai_max_usd_per_million_tokens="10",
    ), httpx.MockTransport(model_response))
    monkeypatch.setattr(generation, "generator", model)
    scope = dict(city="Bengaluru", zone="A", service="payments", error_family="timeout_retry",
                 occurred_at="2026-12-12T12:30:00Z")
    # Give the local fare fixture a registered region for this Bengaluru trace only.
    from app.models import TripSource
    with Session(engine) as db, db.begin():
        db.get(TripSource, "fixture:local").city = "Bengaluru"
    # Publish a synthetic Support signal for the same trip using the normal event endpoint.
    importer = Importer(engine)
    importer.load_links({"T-101"})
    assert importer.ingest("tickets", [dict(scope, ticket_id="trace-signal", trip_id="T-101",
                                           text=fixture_marker, channel="chat", bitext_row=1)])["accepted"] == 1
    response = await client.post("/events", headers={"Authorization": f"Bearer {ingest_token}"},
                                 json={"version": "v4", "source": "alerts",
                                       "records": [dict(scope, event_id="trace-alert")]})
    assert response.json()["accepted"] == 1
    await login("OP-01")
    board = await client.get("/incidents?city=Bengaluru")
    incident, = board.json()["items"]
    assert (await client.get("/incidents?city=Bengaluru")).status_code == 200
    analysis = await client.post("/tickets/TKT-101/analysis", headers=request_headers)
    assert analysis.json()["generation_mode"] == "openai"
    proposed = (await submit(await get_draft(REFUND))).json()
    assert (await client.get("/audit?ticket_id=TKT-101")).status_code == 403

    await login(APPROVER)
    assert (await decide(proposed)).status_code == 200
    effect = await client.post(f"/actions/{proposed['action_id']}/execute", headers=request_headers,
                               json={"version": proposed["version"]})
    assert effect.json()["status"] == "verified"
    assert (await client.get("/audit")).status_code == 403
    with Session(engine) as db, db.begin():
        approver = db.get(Account, APPROVER)
        approver.grants.append("audit")
    await login(APPROVER)
    response = await client.get("/audit?ticket_id=TKT-101")
    assert response.status_code == 200 and response.headers["cache-control"] == "no-store"
    items = response.json()["items"]
    assert {item["ticket_id"] for item in items} == {"TKT-101"}
    assert len({item["trace_id"] for item in items}) == 1 and items[0]["trace_id"]
    by_event = {item["event"]: item for item in items}
    assert {"report_received", "evidence_publication", "correlation", "dispute_analysis",
            "model", "approved", "verified"} <= by_event.keys()
    assert [item["incident_id"] for item in items if item["event"] == "correlation"] == [incident["incident_id"]]
    # Background safety screening may also run. Isolate the accepted fare response.
    fare_attempt, = [item for item in items if item["event"] == "model" and item["outcome"] == "accepted"]
    assert (fare_attempt["provider"], fare_attempt["tokens"]) == ("openai", 57)
    assert fare_attempt["duration_ms"] >= 0
    metrics = response.json()["metrics"]
    assert metrics["pipeline"]["pending"] == 0 and metrics["pipeline"]["last_published_at"]
    assert metrics["mean_first_resolution_ms"] is not None
    assert sum(city["refunded_tickets"] for city in metrics["cities"]) == 1
    assert {"provider": "openai", "outcome": "accepted", "count": 1, "tokens": 57,
            "estimated_cost_usd": "0.000570"} in metrics["models"]
    assert all(marker not in response.text + caplog.text for marker in (
        fixture_marker, "fixture-trace-key", ingest_token, "trace-signal", "trace-alert",
    ))
    draft_path = "/tickets/TKT-101/reply/draft"
    monkeypatch.setattr(generation, "bitext_style_cues", lambda: {"fare_dispute": {"i understand": 1}})
    await login("OP-01")
    draft = await client.post(draft_path, headers=request_headers)
    assert draft.status_code == 200 and "A refund has been processed" in draft.json()["message"]
    assert "Check the original payment method" in draft.json()["message"]
    await login(APPROVER)
    reversed_action = await client.post(f"/actions/{proposed['action_id']}/reverse", headers=request_headers,
                                        json={"version": proposed["version"]})
    assert reversed_action.json()["status"] == "reversed"
    await login("OP-01")
    draft = await client.post(draft_path, headers=request_headers)
    assert draft.status_code == 200 and "A refund has been processed" not in draft.json()["message"]


@pytest.mark.parametrize("example,target", [(REFUND, "PAY-101"), (SUSPENSION, "D-55120")])
async def test_authorised_approval_is_bound_and_durable(action_access, example, target):
    client, engine, login, get_draft, submit, decide = action_access
    fields = await get_draft(example)
    assert fields["target"] == target
    if example == REFUND:
        assert fields["amount"] == "100.00" and fields["currency"] == "INR"
        assert fields["evidence"] == ["T-101", "PAY-101"]
    else:
        assert fields["impact"] == "Block new trips and retain trip history"
        assert fields["evidence"] == ["E-302"] and fields["amount"] is None

    proposed = (await submit(fields)).json()
    assert proposed["status"] == "proposed" and proposed["approved_by"] is None
    assert (await submit(fields)).json() == proposed
    ticket_id = example[0]

    await login(APPROVER)
    queue = await client.get("/actions")
    assert queue.json()["items"] == [proposed]
    if example == SUSPENSION:
        assert (await client.get(f"/safety/{ticket_id}/guidance")).status_code == 403
        assert "completed ride" not in queue.text
    approved = await decide(proposed)
    assert approved.status_code == 200
    assert approved.json()["approved_by"] == APPROVER
    assert (await decide(proposed)).json() == approved.json()

    with Session(engine) as db:
        stored = db.get(ActionProposal, proposed["action_id"])
        assert stored.status == "approved" and stored.snapshot == fields and stored.ticket_id == ticket_id
        audits = db.scalars(select(ActionAudit).order_by(ActionAudit.id)).all()
        assert [(a.event, a.actor_id, a.action_id) for a in audits] == [
            ("proposed", example[2], stored.id), ("approved", APPROVER, stored.id)]
        # Approval only persists a decision. Both the trip and payment evidence stay intact.
        assert db.get(SourceEvent, ("payments", "T-101-settled")).payload["amount"] == "640.00"
        assert db.get(Ticket, ticket_id).assigned_to == example[2]


async def test_legacy_proposal_keeps_its_version_and_approval(action_access):
    client, engine, login, get_draft, submit, decide = action_access
    fields = await get_draft(REFUND)
    proposed = (await submit(fields)).json()
    with Session(engine) as db, db.begin():
        stored = db.get(ActionProposal, proposed["action_id"])
        snapshot = dict(stored.snapshot)
        assert snapshot.pop("ticket_id") == "TKT-101"
        snapshot["case_id"] = "C-101"
        stored.snapshot = snapshot

    # Old snapshots keep their version and still deduplicate retries.
    assert (await submit(fields)).json() == proposed
    await login(APPROVER)
    assert (await client.get("/actions")).json()["items"] == [proposed]
    approved = await decide(proposed)
    assert approved.status_code == 200
    assert approved.json()["ticket_id"] == "TKT-101"
    assert approved.json()["version"] == proposed["version"]
    assert approved.json()["approved_by"] == APPROVER


@pytest.mark.parametrize("example", [REFUND, SUSPENSION])
async def test_incomplete_or_changed_proposals_are_denied_and_audited(action_access, example, caplog):
    _, engine, _, get_draft, submit, _ = action_access
    fields = await get_draft(example)
    required = ["ticket_id", "action_type", "target", "reason", "evidence", "impact", "policy",
                "policy_version", "evidence_version"]
    for field in required:
        response = await submit({k: v for k, v in fields.items() if k != field})
        assert response.status_code == 422
    mismatches = {"target": "INTERNAL-CANARY", "evidence": ["UNVERIFIED"], "policy_version": "2"}
    if example == REFUND:
        mismatches |= {"amount": "100.01", "currency": "USD"}
        for field in ("amount", "currency"):
            assert (await submit({k: v for k, v in fields.items() if k != field})).status_code == 422
    for field, value in mismatches.items():
        response = await submit(dict(fields, **{field: value}))
        assert response.status_code == 409 and "INTERNAL-CANARY" not in response.text
    assert (await submit(dict(fields, requested_by=APPROVER))).status_code == 422
    with Session(engine) as db:
        assert db.scalars(select(ActionProposal)).first() is None
        audits = db.scalars(select(ActionAudit)).all()
        assert len(audits) == len(required) + len(mismatches) + 1 + (2 if example == REFUND else 0)
        assert {a.event for a in audits} == {"proposal_denied"}
        assert {a.reason for a in audits} == {"invalid_input", "proposal_changed"}
        assert {a.actor_id for a in audits} == {example[2]}
    assert "INTERNAL-CANARY" not in caplog.text


async def test_independent_grants_rejection_and_queue_isolation(action_access):
    client, engine, login, get_draft, submit, decide = action_access
    fields = await get_draft(SUSPENSION)
    with Session(engine) as db, db.begin():
        # Give the requester the matching grant too. Independence must still win.
        db.get(Account, "ADM-01").grants.append("trust_and_safety_lead")
    await login("ADM-01")
    proposed = (await submit(fields)).json()
    assert (await decide(proposed)).json() == {"detail": "independent_approver_required"}

    await login("ADM-04")
    assert (await client.get("/actions")).json() == {"items": []}
    assert (await decide(proposed)).json() == {"detail": "approval_grant_required"}

    await login(APPROVER)
    assert (await decide(proposed, version="0" * 64)).status_code == 409
    denied = await client.post(f"/actions/{proposed['action_id']}/decision",
                               json={"version": proposed["version"], "decision": "reject"})
    assert denied.status_code == 403
    rejected = await decide(proposed, approve=False)
    assert rejected.json()["status"] == "rejected" and rejected.json()["approved_by"] is None
    assert (await decide(proposed)).json() == {"detail": "already_decided"}
    with Session(engine) as db:
        rows = db.scalars(select(ActionAudit).order_by(ActionAudit.id)).all()
        assert [(row.event, row.reason) for row in rows] == [
            ("proposed", "safety_investigation_pending"),
            ("decision_denied", "independent_approver_required"),
            ("decision_denied", "approval_grant_required"),
            ("decision_denied", "stale_proposal"),
            ("decision_denied", "origin_denied"),
            ("rejected", "evidence_insufficient"),
            ("decision_denied", "already_decided"),
        ]


@pytest.mark.parametrize("example", [REFUND, SUSPENSION])
async def test_live_evidence_and_approval_revocation(action_access, example):
    client, engine, login, get_draft, submit, decide = action_access
    proposed = (await submit(await get_draft(example))).json()
    await login(APPROVER)
    with Session(engine) as db, db.begin():
        if example == REFUND:
            db.get(SourceEvent, ("policies", "DEMO-FARE-v1")).fingerprint = "4" * 64
        else:
            db.get(SuspensionReview, "TKT-302").reviewed_at = "2026-12-12T14:00:00Z"
    response = await decide(proposed)
    assert response.status_code == 409 and response.json()["detail"] == "stale_proposal"
    with Session(engine) as db, db.begin():
        approver = db.get(Account, APPROVER)
        approver.grants.clear()
    assert (await decide(proposed)).status_code == 401
    assert (await client.get("/actions")).status_code == 401
    with Session(engine) as db:
        assert db.get(ActionProposal, proposed["action_id"]).status == "proposed"
        assert db.scalars(select(ActionAudit.event)).all() == ["proposed", "decision_denied", "decision_denied"]


async def test_simultaneous_decisions_commit_one_outcome(action_access):
    _, engine, login, get_draft, submit, decide = action_access
    proposed = (await submit(await get_draft(REFUND))).json()
    await login(APPROVER)
    approve, reject = await asyncio.gather(decide(proposed), decide(proposed, approve=False))
    assert sorted((approve.status_code, reject.status_code)) == [200, 409]
    with Session(engine) as db:
        audits = db.scalars(select(ActionAudit.event)).all()
        assert audits[0] == "proposed" and audits[1] in ("approved", "rejected")
        assert audits[2:] == ["decision_denied"]


async def test_suspension_requires_assigned_documented_safety_review(action_access, request_headers):
    client, engine, login, _, _, _ = action_access
    await login("ADM-01")
    for ticket_id, expected in (("LC-55120", 404), ("TKT-101", 404), ("TKT-202", 409)):
        if ticket_id == "TKT-202":
            await login("OP-01")
            response = await client.post("/reports", headers=request_headers, json={"fixture": "TKT-202"})
            assert response.status_code == 200
            await login("ADM-01")
        result = await client.get(f"/actions/draft/{ticket_id}", params={"action_type": "deactivate_driver"})
        assert result.status_code == expected

    path = "/tickets/admin-workbench"
    rows = {row["ticket_id"]: row for row in (await client.get(path)).json()["items"]}
    assert rows["TKT-302"]["can_propose_suspension"] is True
    assert rows["TKT-202"]["can_propose_suspension"] is False
    assert {"reference", "driver_id", "reviewed_by", "reviewed_at"}.isdisjoint(rows["TKT-302"])
    with Session(engine) as db, db.begin():
        db.get(Ticket, "TKT-302").assigned_to = None
    rows = {row["ticket_id"]: row for row in (await client.get(path)).json()["items"]}
    assert rows["TKT-302"]["claimable"] is True
    assert rows["TKT-302"]["can_propose_suspension"] is False

    await login("OP-02")
    url = "/actions/draft/TKT-101?action_type=refund"
    assert (await client.get(url)).status_code == 404
    assert (await client.get("http://test/actions")).status_code == 403


async def test_refund_cannot_be_approved_after_case_promotion(action_access):
    client, engine, login, get_draft, submit, decide = action_access
    proposed = (await submit(await get_draft(REFUND))).json()
    await login(APPROVER)
    with Session(engine) as db, db.begin():
        case = db.get(Ticket, "TKT-101")
        case.access_label = case.category = "safety"
        case.assigned_to = "ADM-01"
    assert (await client.get("/actions")).json() == {"items": []}
    assert (await decide(proposed)).json() == {"detail": "stale_proposal"}


@pytest.mark.parametrize("example", [REFUND, SUSPENSION])
async def test_simulated_effect_requires_approval_and_can_reverse(action_access, request_headers, example):
    from app.models import Refund, SuspensionEffect
    from app.services.actions.simulator import accepts_new_trips

    client, engine, login, get_draft, submit, decide = action_access
    fields = await get_draft(example)
    proposed = (await submit(fields)).json()
    route = f"/actions/{proposed['action_id']}"
    payload = {"version": proposed["version"]}

    await login(APPROVER)
    assert (await client.post(route + "/execute", json=payload, headers=request_headers)).status_code == 409
    assert (await decide(proposed)).status_code == 200
    await login(example[2])
    assert (await client.post(route + "/execute", json=payload, headers=request_headers)).status_code == 403
    await login(APPROVER)
    first, second = await asyncio.gather(*(
        client.post(route + "/execute", json=payload, headers=request_headers) for _ in range(2)
    ))
    assert first.status_code == second.status_code == 200
    assert first.json() == second.json() and first.json()["status"] == "verified"

    table = Refund if example == REFUND else SuspensionEffect
    with Session(engine) as db:
        effect = db.scalars(select(table)).one()
        assert effect.action_id == proposed["action_id"]
        assert db.get(Ticket, example[0]).status == "resolved"
        if example == REFUND:
            settlement = db.get(SourceEvent, ("payments", "T-101-settled"))
            assert effect.payment_id == settlement.payload["payment_id"]
            assert effect.amount_cents == 10000 and effect.currency == "INR"
            assert settlement.payload["amount"] == "640.00"
        else:
            assert not accepts_new_trips(db, "D-55120")

    if example == REFUND:
        await login("OP-01")
        after = await client.post("/tickets/TKT-101/analysis", headers=request_headers)
        assert after.json()["recommendation"] == "no_refund"
        await login(APPROVER)

    response = await client.post(route + "/reverse", json=payload, headers=request_headers)
    assert response.status_code == 200 and response.json()["status"] == "reversed"
    assert (await client.post(route + "/reverse", json=payload, headers=request_headers)).json() == response.json()
    assert (await client.post(route + "/execute", json=payload, headers=request_headers)).status_code == 409
    with Session(engine) as db:
        assert db.scalars(select(table)).one().reversed_at
        assert db.get(Ticket, example[0]).status == "in_review"
        assert accepts_new_trips(db, "D-55120")
        events = list(db.scalars(select(ActionAudit.event).where(ActionAudit.action_id == proposed["action_id"])))
        assert all(events.count(event) == 1 for event in ("executed", "verified", "reversed"))
        assert events.count("notification_simulated") == 2


async def test_simulator_rolls_back_failed_verification(action_access, request_headers, monkeypatch):
    from app.models import SuspensionEffect
    from app.services.actions import simulator

    client, engine, login, get_draft, submit, decide = action_access
    fields = await get_draft(SUSPENSION)
    proposed = (await submit(fields)).json()
    await login(APPROVER)
    assert (await decide(proposed)).status_code == 200
    # Model a simulator that fails to observe its just-applied eligibility change.
    monkeypatch.setattr(simulator, "accepts_new_trips", lambda *_: True)
    result = await client.post(f"/actions/{proposed['action_id']}/execute", headers=request_headers,
                               json={"version": proposed["version"]})
    assert result.status_code == 409
    with Session(engine) as db:
        assert db.get(SuspensionEffect, proposed["action_id"]) is None
        assert db.get(ActionProposal, proposed["action_id"]).status == "approved"
        audit = db.scalars(select(ActionAudit).where(ActionAudit.event == "execution_denied")).one()
        assert audit.reason == "effect_verification_failed"


@pytest.mark.parametrize("example", [REFUND, SUSPENSION])
async def test_withdraw_pending_request_only_once(action_access, example, request_headers):
    client, engine, login, get_draft, submit, decide = action_access
    fields = await get_draft(example)
    proposal = (await submit(fields)).json()
    path = f"/actions/{proposal['action_id']}"
    body = {"version": proposal["version"]}

    async def withdraw():
        return await client.post(path + "/withdraw", json=body, headers=request_headers)

    # Even a requester with the correct approval grant cannot decide either way.
    if example == SUSPENSION:
        with Session(engine) as db, db.begin():
            db.get(Account, example[2]).grants.append("trust_and_safety_lead")
    for approve in (True, False):
        assert (await decide(proposal, approve=approve)).status_code == 403
    await login("OP-02")
    assert (await decide(proposal, approve=False)).status_code == 403
    assert (await withdraw()).status_code == 404
    await login(APPROVER)
    assert (await withdraw()).status_code == 404
    await login(example[2])
    assert (await client.post(path + "/withdraw", json=body)).status_code == 403
    stale = await client.post(path + "/withdraw", json={"version": "0" * 64}, headers=request_headers)
    assert stale.status_code == 409
    withdrawn = (await withdraw()).json()
    assert withdrawn["status"] == "withdrawn"
    assert withdrawn["decision_by"] is None and withdrawn["approved_by"] is None
    assert (await withdraw()).json() == withdrawn
    assert (await submit(fields)).json() == withdrawn
    await login(APPROVER)
    for approve in (True, False):
        assert (await decide(proposal, approve=approve)).status_code == 409
    assert (await client.post(path + "/execute", json=body, headers=request_headers)).status_code == 409
    with Session(engine) as db:
        event, = db.scalars(select(ActionAudit).where(ActionAudit.event == "withdrawn")).all()
        assert (event.actor_id, event.action_id) == (example[2], proposal["action_id"])
        assert db.scalar(select(ActionAudit).where(ActionAudit.event == "withdrawal_denied"))


@pytest.mark.parametrize("approve", [True, False])
async def test_withdraw_cannot_overwrite_admin_decision(action_access, request_headers, approve):
    client, engine, login, get_draft, submit, decide = action_access
    proposal = (await submit(await get_draft(REFUND))).json()
    await login(APPROVER)
    result = await decide(proposal, approve=approve)
    assert result.status_code == 200
    await login(REFUND[2])
    response = await client.post(f"/actions/{proposal['action_id']}/withdraw",
                                 headers=request_headers, json={"version": proposal["version"]})
    assert response.status_code == 409
    with Session(engine) as db:
        record = db.get(ActionProposal, proposal["action_id"])
        assert record.status == result.json()["status"] and record.decision_by == APPROVER


async def test_withdraw_rechecks_requester_grant(action_access, request_headers):
    client, engine, login, get_draft, submit, _ = action_access
    proposal = (await submit(await get_draft(SUSPENSION))).json()
    with Session(engine) as db, db.begin():
        db.get(Account, SUSPENSION[2]).grants = []
    path = f"/actions/{proposal['action_id']}/withdraw"
    body = {"version": proposal["version"]}
    # Revocation invalidates the old session. Signing back in cannot restore the grant.
    assert (await client.post(path, headers=request_headers, json=body)).status_code == 401
    await login(SUSPENSION[2])
    assert (await client.post(path, headers=request_headers, json=body)).status_code == 403
    with Session(engine) as db:
        assert db.get(ActionProposal, proposal["action_id"]).status == "proposed"


async def test_withdraw_and_approval_serialize(action_access, request_headers):
    client, engine, login, get_draft, submit, decide = action_access
    proposal = (await submit(await get_draft(REFUND))).json()
    withdrawal = client.build_request("POST", f"/actions/{proposal['action_id']}/withdraw",
                                      headers=request_headers, json={"version": proposal["version"]})
    # The prepared withdrawal keeps its requester cookie. Simulate a separate Admin browser.
    client.cookies.clear()
    await login(APPROVER)
    results = await asyncio.gather(client.send(withdrawal), decide(proposal))
    assert sorted(response.status_code for response in results) == [200, 409]
    with Session(engine) as db:
        winner = db.get(ActionProposal, proposal["action_id"]).status
        assert winner in ("approved", "withdrawn")
        assert db.scalars(select(ActionAudit.event).where(
            ActionAudit.event.in_(("approved", "withdrawn")))).all() == [winner]


@pytest.mark.parametrize("example", [REFUND, SUSPENSION])
async def test_review_details_match_the_proposal_and_hide_restricted_records(action_access, example):
    client, engine, login, get_draft, submit, decide = action_access
    item = (await submit(await get_draft(example))).json()
    path = f"/actions/{item['action_id']}/details"
    own = await client.get(path)
    assert own.status_code == 200 and own.headers["cache-control"] == "no-store"
    await login("OP-02")
    assert (await client.get(path)).status_code == 404
    await login("D-100")
    assert (await client.get(path)).status_code == 403
    await login(APPROVER)
    response = await client.get(path)
    assert response.json() == own.json()
    data = response.json()
    assert data["version"] == item["version"] and data["status"] == "proposed"
    assert [step["event"] for step in data["history"]] == ["proposed"]
    if example == REFUND:
        facts = data["evidence"]
        assert facts["pickup_zone"] == "Indiranagar" and facts["dropoff_zone"] == "Whitefield"
        assert facts["pickup_time"] < facts["dropoff_time"]
        assert facts["components"]["billed_units"] > facts["components"]["eligible_units"]
        assert facts["excess_km"] > 0 and facts["excess_pct"] > 20
        assert facts["submitted_type"] == "fare_dispute" and facts["reported_at"]
        assert "verified detour" in facts["policy_clauses"][0]
        assert {"description", "points", "rider_id", "driver_id", "indicators"}.isdisjoint(facts)
        assert "140.00" in facts["explanation"]
        assert facts["fare"]["settled"] == "640.00" and facts["fare"]["verified"] == "500.00"
        assert facts["fare"]["prior_correction"] == "40.00"
        assert float(facts["actual_km"]) > float(facts["expected_km"])
    else:
        assert set(data["evidence"]) == {"reviewed_at", "reviewed_by", "policy_clauses"}
        assert (await client.get("/safety/TKT-302/guidance")).status_code == 403
    assert (await decide(item, approve=False)).status_code == 200
    after = (await client.get(path)).json()
    assert [step["event"] for step in after["history"]] == ["proposed", "rejected"]
    with Session(engine) as db, db.begin():
        if example == REFUND:
            db.get(SourceEvent, ("policies", "DEMO-FARE-v1")).fingerprint = "4" * 64
        else:
            db.get(SuspensionReview, "TKT-302").reviewed_at = "2026-12-12T14:00:00Z"
    assert (await client.get(path)).json()["evidence"] is None
    with Session(engine) as db, db.begin():
        db.get(Account, APPROVER).grants = []
    assert (await client.get(path)).status_code == 401
